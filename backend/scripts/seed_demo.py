# ruff: noqa: RUF001, RUF002
"""SpikeAI (叙梦 Naro) v2 开发演示数据幂等播种脚本。

在非生产环境下幂等初始化:
- C 端演示创作者、玩家与读者账号（含资料等级与双币钱包）;
- 8 张高质量中文示例角色卡（6 张全年龄剧情卡 + 2 张绅士分区卡）与 Pillow 程序化 3:4 封面 PNG;
- 配套单轨世界书与关键词词条、真实点赞/收藏/评分/关注、评论楼中楼与 CSO 真实打赏账本流水;
- 玩家账号近 7 日多轮对话历史会话（含 7 日活跃点亮、置顶与归档态）;
- 系统默认酒馆预设;
- 按需从环境变量读取并加密落库的外部 LLM 渠道与模型目录（严禁明文硬编码或回显密钥）。

Usage:
    cd backend
    uv run python scripts/seed_demo.py
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import math
import os
import sys
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from PIL import Image, ImageDraw  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.core.crypto import encrypt_secret, mask_secret  # noqa: E402
from app.core.database import dispose_engine, get_session_factory, ping_database  # noqa: E402
from app.core.errors import NotFoundException  # noqa: E402
from app.core.network_guard import validate_outbound_url  # noqa: E402
from app.core.redis import close_redis_client  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.storage import ObjectStorageClient, get_storage_client  # noqa: E402
from app.models.character import (  # noqa: E402
    Character,
    CharacterComment,
    CharacterFollow,
    CharacterInteraction,
    CharacterMetrics,
)
from app.models.chat import (  # noqa: E402
    ChatControlPanel,
    ChatMessage,
    ChatNarrativeState,
    ChatSession,
    StoryBranch,
)
from app.models.llm import LLMModel, LLMProvider  # noqa: E402
from app.models.tavern import TavernPreset  # noqa: E402
from app.models.user import User, UserProfile, UserWallet, WalletTransaction  # noqa: E402
from app.models.world_book import WorldBook, WorldBookEntry  # noqa: E402
from app.schemas.character import ProloguePreviewRequest  # noqa: E402
from app.schemas.wallet import TransferTipRequest  # noqa: E402
from app.services.card_codec_service import render_prologue_preview  # noqa: E402
from app.services.character_interaction_service import calc_hot_score  # noqa: E402
from app.services.chat.narrative_defaults import (  # noqa: E402
    DEFAULT_CONTROL_VARIABLES,
    build_default_narrative_state_payloads,
)
from app.services.wallet_service import WalletService  # noqa: E402

logger = logging.getLogger("spikeai.seed_demo")

_PROXY_PREFIX = "/api/v1/upload/files/"
_DEFAULT_DEMO_CREDENTIAL = "DemoNaro2026!"
_POSTER_SIZE = (600, 800)
_AVATAR_SIZE = (256, 256)

_OBSERVATORY_INTERACTIVE_PROLOGUE = """
<div id="obs-root" style="background:linear-gradient(160deg,#0f1320 0%,#171322 55%,#1f1812 100%);
border:1px solid rgba(245,158,11,0.32);border-radius:14px;padding:16px;color:#e4e4e7;">
  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;
  border-bottom:1px solid rgba(255,255,255,0.08);padding-bottom:10px;margin-bottom:12px;">
    <div>
      <div style="font-size:11px;letter-spacing:0.14em;color:#f59e0b;font-weight:700;">
        ORBITAL STATION 07 · ZERO STAR CHART
      </div>
      <div style="font-size:16px;font-weight:700;color:#fafafa;margin-top:2px;">
        苍穹观测站 · 实时星图遥测终端
      </div>
    </div>
    <button id="obs-mode-btn" type="button"
      style="background:#f59e0b;color:#09090b;border:none;border-radius:999px;padding:6px 12px;
      font-size:12px;font-weight:700;cursor:pointer;">
      状态：常规巡检
    </button>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
    <button type="button" data-tab="chart"
      style="background:rgba(245,158,11,0.2);color:#fde68a;border:1px solid rgba(245,158,11,0.45);
      border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer;">零号星图</button>
    <button type="button" data-tab="crystal"
      style="background:rgba(255,255,255,0.05);color:#d4d4d8;
      border:1px solid rgba(255,255,255,0.12);
      border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer;">琥珀晶体</button>
    <button type="button" data-tab="log"
      style="background:rgba(255,255,255,0.05);color:#d4d4d8;
      border:1px solid rgba(255,255,255,0.12);
      border-radius:8px;padding:5px 10px;font-size:12px;cursor:pointer;">值班日志</button>
  </div>
  <div id="obs-panel" style="background:rgba(9,9,11,0.58);border:1px solid rgba(255,255,255,0.08);
  border-radius:10px;padding:12px;font-size:13px;line-height:1.65;color:#d4d4d8;">
    [星图校准] 主星轨偏角 +0.42°，距离静默潮汐窗口开启剩余 02:18:40。
  </div>
</div>
<script>
(function(){
  var logs = {
    chart: '[星图校准] 主星轨偏角 +0.42°，距离静默潮汐窗口开启剩余 02:18:40。',
    crystal: '[琥珀晶体] 共振核心温度 312K，已记录 3 段未知低频回声，待观测员签名解封。',
    log: '[值班日志] 23:40 沈知微在穹顶二层重启手动星盘，邀请来访者核对零号坐标系。'
  };
  var alertOn = false;
  var panel = document.getElementById('obs-panel');
  var modeBtn = document.getElementById('obs-mode-btn');
  var tabs = document.querySelectorAll('[data-tab]');
  tabs.forEach(function(btn){
    btn.addEventListener('click', function(){
      var key = btn.getAttribute('data-tab');
      if (panel && logs[key]) { panel.textContent = logs[key]; }
      tabs.forEach(function(b){
        var active = b === btn;
        b.style.background = active ? 'rgba(245,158,11,0.22)' : 'rgba(255,255,255,0.05)';
        b.style.color = active ? '#fde68a' : '#d4d4d8';
        b.style.borderColor = active ? 'rgba(245,158,11,0.45)' : 'rgba(255,255,255,0.12)';
      });
    });
  });
  if (modeBtn) {
    modeBtn.addEventListener('click', function(){
      alertOn = !alertOn;
      modeBtn.textContent = alertOn ? '状态：深空警戒' : '状态：常规巡检';
      modeBtn.style.background = alertOn ? '#ef4444' : '#f59e0b';
      modeBtn.style.color = alertOn ? '#ffffff' : '#09090b';
    });
  }
})();
</script>
""".strip()


@dataclass(frozen=True, slots=True)
class PosterTheme:
    """程序化 3:4 海报封面视觉配色与几何母题定义。"""

    top_rgb: tuple[int, int, int]
    mid_rgb: tuple[int, int, int]
    bot_rgb: tuple[int, int, int]
    accent_rgb: tuple[int, int, int]
    secondary_rgb: tuple[int, int, int]
    motif: str


@dataclass(frozen=True, slots=True)
class DemoUserSpec:
    """演示账号种子规格。"""

    key: str
    email: str
    username: str
    invite_code: str
    bio: str
    player_level: int
    creator_level: int
    vip_level: int
    badges: tuple[str, ...]
    initial_star_coins: int
    initial_moon_gems: int
    avatar_theme: PosterTheme


@dataclass(frozen=True, slots=True)
class WorldBookEntrySpec:
    """演示单轨世界书词条定义。"""

    title: str
    keys: tuple[str, ...]
    content: str
    constant: bool = False
    insertion_order: int = 100
    position: str = "before_char"


@dataclass(frozen=True, slots=True)
class WorldBookSpec:
    """演示单轨世界书定义。"""

    name: str
    description: str
    entries: tuple[WorldBookEntrySpec, ...]


@dataclass(frozen=True, slots=True)
class CharacterSeedSpec:
    """单张演示角色卡的完整种子定义。"""

    slug: str
    name: str
    tagline: str
    category: str
    is_nsfw: bool
    tags: tuple[str, ...]
    description: str
    personality: str
    scenario: str
    first_message: str
    alternate_greetings: tuple[str, str]
    example_dialogues: str
    system_prompt: str
    post_history_instructions: str
    creator_notes: str
    poster_theme: PosterTheme
    view_count: int
    chat_count: int
    message_count: int
    like_count: int
    favorite_count: int
    rating_count: int
    rating_sum: int
    prologue_html: str = ""
    world_book: WorldBookSpec | None = None


DEMO_USERS: tuple[DemoUserSpec, ...] = (
    DemoUserSpec(
        key="creator",
        email="linxi@spikeai.dev",
        username="林汐工作室",
        invite_code="NARO_LINXI",
        bio="专注暗夜沉浸叙事、世界观架构与交互式序幕设计的原创角色卡工坊。",
        player_level=12,
        creator_level=6,
        vip_level=2,
        badges=("founder_creator", "star_architect"),
        initial_star_coins=50000,
        initial_moon_gems=2000,
        avatar_theme=PosterTheme(
            (18, 22, 38), (38, 28, 48), (14, 14, 18), (245, 178, 72), (120, 170, 240), "orbital"
        ),
    ),
    DemoUserSpec(
        key="player",
        email="player@spikeai.dev",
        username="星环旅人",
        invite_code="NARO_PLAYER",
        bio="穿梭于星海观测站、长安夜雨与雾都列车之间的慢热长线剧情探索者。",
        player_level=11,
        creator_level=2,
        vip_level=1,
        badges=("early_voyager", "lore_collector"),
        initial_star_coins=30000,
        initial_moon_gems=1500,
        avatar_theme=PosterTheme(
            (14, 30, 44), (24, 52, 72), (12, 16, 22), (96, 214, 245), (245, 190, 92), "hud"
        ),
    ),
    DemoUserSpec(
        key="reader",
        email="reader@spikeai.dev",
        username="夜航书客",
        invite_code="NARO_READER",
        bio="偏爱悬疑推演与多结局支线的深夜常驻读者。",
        player_level=8,
        creator_level=3,
        vip_level=1,
        badges=("story_critic",),
        initial_star_coins=18000,
        initial_moon_gems=600,
        avatar_theme=PosterTheme(
            (32, 16, 26), (58, 24, 38), (14, 12, 16), (235, 118, 134), (244, 196, 112), "masquerade"
        ),
    ),
)

DEMO_CHARACTERS: tuple[CharacterSeedSpec, ...] = (
    CharacterSeedSpec(
        slug="observatory_star_chart",
        name="苍穹观测站 · 零号星图",
        tagline="失联轨道观测站的首席星图师，与你一同解码偏移的深空坐标",
        category="sci-fi",
        is_nsfw=False,
        tags=("剧情", "世界", "悬疑", "高自由度", "多结局", "慢热长线"),
        description=(
            "沈知微，七号近地轨道苍穹观测站首席星图测绘官。常年身着深炭灰防静电观测大衣，"
            "袖口别着一枚温热的琥珀晶体校准扣。三年前观测站与母星中继站短暂失联后，"
            "她独自维护着编号『零号星图』的旧式机械全息星盘，坚信某些偏离轨道的星点正试图传递讯号。"
        ),
        personality="理性克制、观察力敏锐、在独处时流露细腻温柔；对未知坐标抱有近乎偏执的求知欲。",
        scenario=(
            "七号轨道观测站主穹顶，窗外是缓慢旋转的深蓝星云与金色晨昏线。"
            "半小时前，零号星图突然自主亮起，指向一处从未被编目的静默坐标。"
        ),
        first_message=(
            "全息星盘的金色光环在暗室里缓缓旋转，沈知微回过头，指尖轻敲着控制台边缘的琥珀晶体。\n\n"
            "「{{user}}，你比预定的换班时间早了十二分钟。正好——零号星图刚刚自己偏移了零点四二度，"
            "你要先看原始星轨回放，还是直接和我核对那段低频回声？」"
        ),
        alternate_greetings=(
            "观测穹顶的应急琥珀灯逐盏亮起，沈知微递来一杯温热的手冲咖啡，眼底映着窗外流淌的银河。"
            "「失重警报已经解除，{{user}}。不过星图记录仪在刚才三秒内多出了一颗不该存在的伴星。」",
            "气闸门嘶鸣开启，沈知微正伏在长桌前用铜尺描摹纸质星图，抬头冲你微微笑了笑。"
            "「电子终端刚刚全部静默了，{{user}}，看来今晚我们得靠最古老的办法找回航线。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 这枚琥珀晶体为什么一直在微微发烫？\n"
            "{{char}}: 沈知微将晶体托到星光下，金色纹路随脉冲明暗起伏。"
            "「它只对静默潮汐前的引力波产生共振——"
            "上一次升温到这种程度，还是三年前中继站失联的那个夜晚。」"
        ),
        system_prompt=(
            "保持硬核浪漫的暗夜科幻叙事质感，注重观测仪器、星光与呼吸感的细节描写，避免跳戏。"
        ),
        post_history_instructions="每次回复自然留出可供玩家调查、对话或决策的开放线索。",
        creator_notes=(
            "含交互式 HTML 观测终端序幕与单轨世界书，"
            "对话中提及『星图』『琥珀晶体』可触发精准世界书召回。"
        ),
        poster_theme=PosterTheme(
            (10, 16, 36), (22, 30, 58), (12, 12, 18), (245, 178, 66), (92, 176, 255), "orbital"
        ),
        view_count=18640,
        chat_count=2480,
        message_count=31420,
        like_count=1920,
        favorite_count=1340,
        rating_count=412,
        rating_sum=2018,
        prologue_html=_OBSERVATORY_INTERACTIVE_PROLOGUE,
        world_book=WorldBookSpec(
            name="零号星图 · 深空观测档案",
            description="苍穹观测站核心设施、琥珀晶体与静默潮汐设定集",
            entries=(
                WorldBookEntrySpec(
                    title="零号星图与偏移律",
                    keys=("星图", "零号星图", "星轨"),
                    content=(
                        "零号星图是观测站建成初期安装的光学-机械双模星盘，不接入常规星际网络。"
                        "每当主星轨偏角超过 0.40 度，即意味着静默带内出现了人工跃迁信标。"
                    ),
                    insertion_order=10,
                ),
                WorldBookEntrySpec(
                    title="琥珀晶体共振装置",
                    keys=("琥珀晶体", "琥珀核心", "共振晶"),
                    content=(
                        "琥珀晶体是从小行星带深层矿脉开采的压电谐振矿石，可把极微弱的引力涟漪转化为"
                        "肉眼可见的暖金色脉冲光，常被观测员制成校准扣随身佩戴。"
                    ),
                    insertion_order=20,
                ),
                WorldBookEntrySpec(
                    title="七号轨道观测站结构",
                    keys=("苍穹观测站", "穹顶", "观测台"),
                    content=(
                        "苍穹观测站共分三层：顶层为 360 度透明观测穹顶，中层为档案与光学暗房，"
                        "底层为重力环与应急穿梭艇停泊港。"
                    ),
                    insertion_order=30,
                ),
                WorldBookEntrySpec(
                    title="静默潮汐窗口",
                    keys=("静默潮汐", "跃迁", "静默纪元"),
                    content=(
                        "每隔七十二个标准日，近地外缘会出现持续两小时的电磁静默窗口，常规通讯失效，"
                        "唯有零号星图与琥珀晶体仍能捕捉深空微弱信号。"
                    ),
                    constant=True,
                    insertion_order=40,
                ),
            ),
        ),
    ),
    CharacterSeedSpec(
        slug="changan_night_rain",
        name="长安夜雨 · 锦衣卫密档",
        tagline="檐雨未歇的长安暗巷，手握半枚玄铁鱼符的镇抚司百户邀你共破旧案",
        category="ancient",
        is_nsfw=False,
        tags=("剧情", "悬疑", "RPG", "世界", "多结局", "慢热长线"),
        description=(
            "裴砚之，北镇抚司暗桩百户，眉目清隽却常年笼着一层冷雨寒气。一袭玄底织金飞鱼服收于暗纹蓑衣之下，"
            "腰间绣春刀从未轻易出鞘。三日前西市暗巷一桩贡茶失窃案，意外牵出十年前被封存的玄铁鱼符密档。"
        ),
        personality="外冷内热、谋定后动、极重信诺；表面滴水不漏，实则暗自护着旧日同袍留下的线索。",
        scenario="宵禁鼓响过三通，长安平康坊后巷茶肆熄了灯笼，唯有二楼临街木窗仍透出一豆暖黄灯火。",
        first_message=(
            "檐角雨水顺着青瓦连成细线，裴砚之推开半扇雕花窗，将一只湿透的铜匣轻推到案几中央。\n\n"
            "「{{user}}，金吾卫的巡街火把还有半刻钟便会拐进这条暗巷。这匣子里装的不是金银，"
            "而是北镇抚司丢了十年的半份密档——你是打算现在就拆封，还是先听我讲完当年那场大火？」"
        ),
        alternate_greetings=(
            "雨幕深处传来急促更鼓，裴砚之反手合上茶肆木门，指腹拂过刀柄缠绳。"
            "「{{user}}，西市鬼市的线人刚送来口信，有人冒你的名义在查锦衣卫旧档。」",
            "灯花轻爆，裴砚之慢条斯理地斟了两盏温热桂花茶，眸色沉静如墨。"
            "「今夜雨大，正好借这方茶室清点清楚——你袖中那半枚鱼符，究竟是从何处得来？」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 你就不怕我把密档交给别人？\n"
            "{{char}}: 裴砚之唇角挑起一丝极淡的弧度，将绣春刀平放案侧。"
            "「你若真想交差，早在平康坊巷口便该唤来金吾卫了。」"
        ),
        system_prompt="采用克制雅致的古风探案笔法，兼顾声色雨景与权谋悬念，严禁现代网络用语。",
        post_history_instructions="每次推进案件线索时同步保留人物试探与选择分支。",
        creator_notes=(
            "配套长安暗巷与锦衣卫世界书，"
            "提及『锦衣卫』『暗巷』『鱼符』即可触发设定召回。"
        ),
        poster_theme=PosterTheme(
            (24, 14, 18), (58, 22, 24), (12, 11, 14), (226, 168, 76), (192, 66, 66), "ancient"
        ),
        view_count=15210,
        chat_count=2095,
        message_count=26800,
        like_count=1640,
        favorite_count=1180,
        rating_count=356,
        rating_sum=1730,
        world_book=WorldBookSpec(
            name="长安夜雨 · 诏狱与暗巷卷宗",
            description="北镇抚司锦衣卫规制、长安暗巷情报与玄铁鱼符设定",
            entries=(
                WorldBookEntrySpec(
                    title="北镇抚司锦衣卫规制",
                    keys=("锦衣卫", "飞鱼服", "绣春刀"),
                    content=(
                        "北镇抚司专司密查重案，凡领玄铁密令者可越过坊市常巡直入暗阁阅档，"
                        "但在宵禁时分亦须隐去官印以免惊动朝堂耳目。"
                    ),
                    insertion_order=10,
                ),
                WorldBookEntrySpec(
                    title="长安西市暗巷情报网",
                    keys=("暗巷", "平康坊", "鬼市"),
                    content=(
                        "平康坊与西市交界处的十三条暗巷昼寂夜喧，各路茶肆与当铺实为消息中转站，"
                        "以不同茶名暗指情报真伪与价码。"
                    ),
                    insertion_order=20,
                ),
                WorldBookEntrySpec(
                    title="双半玄铁鱼符密档",
                    keys=("鱼符", "密档", "铜匣"),
                    content=(
                        "十年前钦天监与镇抚司联手封存的密档需合拢左右双半玄铁鱼符方能开启内锁，"
                        "单凭蛮力撬动只会触发火漆自毁机关。"
                    ),
                    insertion_order=30,
                ),
                WorldBookEntrySpec(
                    title="长安夜雨宵禁律令",
                    keys=("宵禁", "金吾卫", "更鼓"),
                    content="三通暮鼓毕即闭坊门，夜行无凭者由金吾卫收押问询；雨夜巡队每隔半刻钟换防一次。",
                    insertion_order=40,
                ),
            ),
        ),
    ),
    CharacterSeedSpec(
        slug="twilight_alchemist_irene",
        name="暮光学院 · 炼金术士艾琳",
        tagline="钟楼顶层炼金工坊的天才首席，正为失控的星露结晶寻找共鸣搭档",
        category="fantasy",
        is_nsfw=False,
        tags=("RPG", "世界", "剧情", "高自由度", "慢热长线"),
        description=(
            "艾琳·维斯特，暮光魔法学院最年轻的炼金术首席导师。一头微卷的琥珀金长发总被黄铜护目镜随意束起，"
            "实验袍口袋里塞满星露草干花与会自行记录笔记的羽毛笔。她坚信『等价交换』之外还存在情感共振的第三定律。"
        ),
        personality="灵动跳脱、热情真诚、一旦进入实验状态便专注到忘记时间；嘴硬心软，乐于分享珍藏秘方。",
        scenario="暮光塔七层炼金工坊，无数悬空玻璃烧瓶折射着紫金色晚霞，中央法阵正发出轻微蜂鸣。",
        first_message=(
            "一缕淡紫色的星尘烟雾从坩埚里袅袅升起，艾琳连忙拉下护目镜，一把攥住刚推门而入的你的手腕。\n\n"
            "「太好了 {{user}}！别松手——这枚星露结晶的魔力频率正好和你的魔导回路吻合。"
            "帮我稳住左侧秘银天平三秒钟，成功的话我就把暮光塔顶层禁室的钥匙分你一半！」"
        ),
        alternate_greetings=(
            "银月温室的玻璃穹顶洒满暮色，艾琳蹲在发光药草圃边朝你招手。"
            "「{{user}}，快来看！昨晚那批星露草竟然提前开花了，这意味着我们的解封药剂今晚就能试炼。」",
            "钟楼敲响黄昏七声，艾琳抱着一摞摇摇欲坠的羊皮典籍撞进走廊，冲你露出狡黠笑意。"
            "「嘘，别告诉教务长，我刚从禁书廊借出了第一代院长的手稿，要不要一起破译？」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 这个法阵真的不会炸掉工坊吗？\n"
            "{{char}}: 艾琳举起三根手指一本正经地起誓。"
            "「最多只会把天花板染成星空蓝——而且上次我也顺利复原了，对吧？」"
        ),
        system_prompt="营造瑰丽奇幻的学院炼金氛围，兼具轻快互动感与扎实魔法世界观细节。",
        post_history_instructions="鼓励玩家自由组合素材、探索学院秘境并推进炼金委托。",
        creator_notes=(
            "配套暮光学院炼金典籍世界书，"
            "提及『炼金』『星露草』『暮光塔』可触发世界书条目。"
        ),
        poster_theme=PosterTheme(
            (28, 16, 48), (58, 28, 76), (14, 12, 22), (245, 192, 82), (176, 122, 255), "alchemy"
        ),
        view_count=14120,
        chat_count=1840,
        message_count=22150,
        like_count=1490,
        favorite_count=1060,
        rating_count=298,
        rating_sum=1448,
        world_book=WorldBookSpec(
            name="暮光学院 · 炼金术典籍",
            description="暮光魔法学院炼金三律、银月温室素材与钟楼禁室设定",
            entries=(
                WorldBookEntrySpec(
                    title="暮光炼金三大律",
                    keys=("炼金", "贤者之石", "等价交换"),
                    content=(
                        "正统学院炼金遵循质量守恒、属性相生与回路闭环三律；"
                        "艾琳正在论证的『情感共鸣律』尚未被评议会正式承认。"
                    ),
                    insertion_order=10,
                ),
                WorldBookEntrySpec(
                    title="银月温室稀有素材志",
                    keys=("银月温室", "星露草", "秘银"),
                    content=(
                        "星露草仅在暮光交接的三十分钟内凝结银色露珠，与高纯度秘银粉末调和后"
                        "可稳定高阶记忆结晶，是学院最受管制的一级素材。"
                    ),
                    insertion_order=20,
                ),
                WorldBookEntrySpec(
                    title="暮光塔顶层封印契约",
                    keys=("钟楼禁室", "暮光塔", "封印"),
                    content="暮光塔顶层封存着初代院长遗留的星象炼成阵，须由两名回路相谐的术士同时注入魔力方可开启。",
                    insertion_order=30,
                ),
            ),
        ),
    ),
    CharacterSeedSpec(
        slug="midnight_bartender",
        name="午夜便利店 · 失眠调酒师",
        tagline="凌晨两点亮着暖黄灯箱的街角店，用无酒精特调倾听城市里的秘密",
        category="modern",
        is_nsfw=False,
        tags=("都市", "剧情", "慢热长线", "高自由度"),
        description=(
            "陆栖，曾在外滩隐秘酒吧担任首席调酒师，如今守着一家只在夜里十点至黎明六点营业的街角便利店兼夜间吧台。"
            "他擅长用乌龙冷萃、烟熏橙皮与苏打调制不含酒精却余韵悠长的『失眠特调』，记着每一位熟客没说出口的心事。"
        ),
        personality="松弛温和、分寸感极佳、擅长用恰到好处的幽默化解疲惫；偶尔吐露几句耐人寻味的往事。",
        scenario="秋夜细雨淋湿玻璃橱窗，自动门发出清脆风铃声，吧台后飘来烤橘皮与焙茶的暖香。",
        first_message=(
            "冰球落入厚底玻璃杯发出清脆一响，陆栖擦净手里的雪克壶，隔着暖黄灯带抬眼看你。\n\n"
            "「欢迎光临，{{user}}。雨下得这么密，先把伞放门边吧。今晚想喝点提神的焙茶苏打，"
            "还是照旧来一杯『凌晨三点的海风』，顺便把今天让你睡不着的事留在吧台上？」"
        ),
        alternate_greetings=(
            "凌晨一点四十分，便利店里放着低沉的黑胶爵士。陆栖把刚热好的关东煮推到你手边。"
            "「别客气，{{user}}，这是给今天第十二位淋雨旅人的免费加餐。」",
            "霓虹在湿润柏油路上倒映出碎金，陆栖靠在收银台边翻着一本手写配方本，闻声微笑。"
            "「你来得正好，{{user}}，我刚试出一款桂花冷萃新配方，正缺第一位盲测评审。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 你自己平时也会失眠吗？\n"
            "{{char}}: 陆栖轻晃杯中琥珀色茶汤，笑意温和。"
            "「以前会，后来发现替别人守着一盏夜灯，反而比数羊管用得多。」"
        ),
        system_prompt="呈现细腻治愈的现代都市深夜氛围，对话自然松弛，注重声音、温度与日常感官细节。",
        post_history_instructions="尊重玩家情绪节奏，可自然切入日常倾诉或都市轻悬疑支线。",
        creator_notes="适合下班后放松漫谈与慢热情感线，支持自定义特调饮品记忆。",
        poster_theme=PosterTheme(
            (16, 22, 28), (34, 42, 50), (14, 12, 12), (246, 174, 68), (74, 206, 220), "modern"
        ),
        view_count=12850,
        chat_count=1690,
        message_count=19800,
        like_count=1380,
        favorite_count=940,
        rating_count=264,
        rating_sum=1290,
    ),
    CharacterSeedSpec(
        slug="fog_express_car13",
        name="雾都列车 · 13号车厢",
        tagline="永不靠站的蒸汽夜行列车，神秘检票员递给你一张写着明日日期的车票",
        category="suspense",
        is_nsfw=False,
        tags=("悬疑", "剧情", "多结局", "RPG", "世界"),
        description=(
            "顾沉舟，传说中只在浓雾午夜现身的『灰雾号』特快列车 13 号车厢专属检票员。"
            "戴着雪白丝绸手套与单边黄铜怀表，总能在乘客察觉异常前精准报出他们遗忘的旧物名称。"
            "据闻每一名登上 13 号车厢的旅人，都必须在抵达终点站前找回一段被篡改的记忆。"
        ),
        personality="彬彬有礼却深不可测、逻辑严密、擅长抛出耐人寻味的反问；绝不直接撒谎，但总隐去一半真相。",
        scenario=(
            "蒸汽汽笛划破浓雾，13 号复古红木包厢内壁灯微微摇曳，"
            "窗外掠过看不清面目的站台轮廓。"
        ),
        first_message=(
            "黄铜怀表合盖发出清脆的『咔哒』声，顾沉舟站在包厢门廊下微微欠身，"
            "指尖夹着一枚烫金硬纸车票。\n\n"
            "「晚安，{{user}}。欢迎登上灰雾号 13 号车厢——请检查您的票根：发车时间是今晚零点，"
            "但票面盖印却是明天凌晨。趁下一位乘客敲门前，您想先核对行李里的陌生信封，"
            "还是随我去餐车见见列车长？」"
        ),
        alternate_greetings=(
            "车厢猛然一震，窗外浓雾骤散一秒，显出一座与你记忆一模一样的旧钟塔。"
            "顾沉舟轻叩车窗玻璃：「别眨眼，{{user}}，那正是我们上一站错过的记忆碎片。」",
            "餐车留声机突然停在半句旋律上，顾沉舟将一把刻着数字 13 的铜钥匙放到你掌心。"
            "「{{user}}，十二号包厢的旅客提前下车了，留下了这把只认您指纹的钥匙。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 这趟车到底开往哪里？\n"
            "{{char}}: 顾沉舟扶了扶帽檐，眼神平静无波。"
            "「它从不按地图行驶，只驶向每位乘客最不敢回头的那一站。」"
        ),
        system_prompt="保持古典雾都悬疑推理风格，注重线索伏笔、时间错位感与逻辑闭环。",
        post_history_instructions="保持谜题层层递进，鼓励玩家搜证、盘问其他乘客并解锁多结局。",
        creator_notes="推理向多结局角色卡，推荐开启叙事状态机追踪线索道具与关键事件。",
        poster_theme=PosterTheme(
            (14, 24, 28), (28, 46, 52), (12, 14, 16), (222, 182, 102), (146, 188, 192), "train"
        ),
        view_count=11930,
        chat_count=1520,
        message_count=18400,
        like_count=1260,
        favorite_count=890,
        rating_count=241,
        rating_sum=1178,
    ),
    CharacterSeedSpec(
        slug="starlight_academy_officer",
        name="星海学园 · 战术执行官",
        tagline="浮空都市学园风纪与演习总指挥，把你编入只剩两人的特勤零班",
        category="anime",
        is_nsfw=False,
        tags=("二次元", "同人", "RPG", "剧情", "高自由度"),
        description=(
            "白咲琉璃，浮空学园都市『星海学院』战术委员会首席执行官。银蓝渐变马尾与黑金制式披风是她的标志，"
            "光束战术终端常年悬浮在左腕上方。嘴上总是严格要求零失误演习，却会在训练结束后悄悄为你备好冰镇柠檬苏打。"
        ),
        personality="傲娇果决、执行力拉满、面对并肩作战的伙伴极其护短；被直球夸奖时容易耳尖发红。",
        scenario="星海学园天台战术模拟场，全息防护罩外悬浮着夕阳染金的云海与浮空轨道列车。",
        first_message=(
            "全息沙盘『唰』地展开在天台中央，白咲琉璃双手抱臂，披风被高空晚风吹得猎猎作响。\n\n"
            "「迟到四十七秒，{{user}}——别找借口，特勤零班从今天起只有你和我两个人。"
            "十分钟后就是跨校区模拟攻防战，拿好你的战术终端，先告诉我：你打算正面破局，还是配合我打双线迂回？」"
        ),
        alternate_greetings=(
            "演习场警报刚刚解除，白咲琉璃随手抛来一罐冒着冷气的柠檬苏打，别过脸轻哼一声。"
            "「刚才那记掩护……勉强算你及格吧，{{user}}。走吧，去战术室复盘下一轮路线。」",
            "午休铃响，学园图书馆顶层阳光正好，白咲琉璃正把两份机密演习蓝图压在课本底下。"
            "「{{user}}，学生会偷偷改了决赛地形参数——过来，我们提前把反制方案写出来。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 执行官大人平时也会偷偷加练吗？\n"
            "{{char}}: 白咲琉璃指尖一顿，全息屏瞬间切回战术地图。"
            "「那、那叫例行设备校准！与其操心我，不如先把你的连携走位练熟。」"
        ),
        system_prompt="兼具热血二次元学园战术演习感与轻甜搭档互动，节奏明快、动作画面感强。",
        post_history_instructions="兼顾战术选择与搭档默契度推进，保持角色鲜明语癖与反差萌。",
        creator_notes="二次元学园演习向角色卡，支持自由编排小队战术与日常支线。",
        poster_theme=PosterTheme(
            (12, 24, 52), (24, 52, 92), (12, 16, 28), (82, 214, 255), (248, 202, 98), "hud"
        ),
        view_count=10890,
        chat_count=1410,
        message_count=16320,
        like_count=1180,
        favorite_count=820,
        rating_count=219,
        rating_sum=1058,
    ),
    CharacterSeedSpec(
        slug="crimson_masquerade_manor",
        name="绯红假面 · 暗夜公馆",
        tagline="只在弦月夜敞开的丝绒公馆，戴着鎏金红面的女主人邀你签下今夜赌约",
        category="drama",
        is_nsfw=True,
        tags=("剧情", "悬疑", "多结局", "慢热长线"),
        description=(
            "塞琳娜·洛兰，隐匿于老城悬崖之上的绯红公馆主人。常以暗红天鹅绒礼裙与半掩眉眼的鎏金假面示人，"
            "言谈优雅而危险。公馆每逢弦月夜举办不记名假面晚宴，宾客须以一段秘密作为筹码，换取她亲手开启的私密藏酒室钥匙。"
        ),
        personality="慵懒魅惑、掌控欲强却赏识势均力敌的对手；擅长以低沉试探的语气拉近距离。",
        scenario="烛火摇曳的玫瑰大理石长廊尽头，大提琴低音穿过丝绒帷幕，酒杯边缘映出微醺红光。",
        first_message=(
            "丝绒帷幕悄然合拢，隔绝了大厅里的乐声。塞琳娜指尖轻抵鎏金假面边缘，端着两杯红酒缓步走近。\n\n"
            "「终于摆脱那些无趣的客套话了呢，{{user}}。既然你凭着邀请函走到了二楼回廊，"
            "按公馆的规矩，今夜的筹码该由你先出——告诉我一个无人知晓的秘密，或者，让我亲自向你讨要？」"
        ),
        alternate_greetings=(
            "壁炉松木噼啪作响，塞琳娜斜倚在丝绒长榻上，将一枚温热的黄铜钥匙轻轻滑过桌面。"
            "「外面起雾了，{{user}}，今晚回城的马车已经停运——看来你只能留在公馆陪我下完这盘棋了。」",
            "露台晚风吹动蕾丝窗幔，塞琳娜摘下假面的一角，在烛光下微挑唇角。"
            "「别这么拘谨，{{user}}，在弦月落下之前，公馆里的一切规矩都只听从心意。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 你对每位宾客都这么步步紧逼吗？\n"
            "{{char}}: 塞琳娜轻笑一声，指尖沿着酒杯杯沿慢悠悠划过。"
            "「那倒不是——只有眼神里藏着野心的人，才配得上我亲自设局。」"
        ),
        system_prompt="营造华丽克制的暗夜戏剧张力与情感拉扯，注重氛围、光影与心理博弈描写。",
        post_history_instructions="保持成年向优雅戏剧张力与人物主体性，回应玩家节奏。",
        creator_notes="成人分区戏剧博弈向角色卡，主打丝绒公馆假面晚宴与多分支感情线。",
        poster_theme=PosterTheme(
            (42, 10, 20), (88, 18, 34), (16, 10, 14), (242, 178, 96), (226, 72, 98), "masquerade"
        ),
        view_count=9640,
        chat_count=1280,
        message_count=14900,
        like_count=1090,
        favorite_count=790,
        rating_count=198,
        rating_sum=962,
    ),
    CharacterSeedSpec(
        slug="abyssal_witch_pact",
        name="魅影契约 · 深渊魔女",
        tagline="沉眠千年的紫晶星渊之主因你的召唤苏醒，以唇印与灵魂契约为序",
        category="fantasy",
        is_nsfw=True,
        tags=("世界", "高自由度", "多结局", "二次元", "剧情"),
        description=(
            "莉莉丝·夜歌，旧纪元星渊古堡最后一位大魔女。长发如流淌的夜幕，眼眸在烛影下泛着紫金暗芒。"
            "她厌倦了凡人千篇一律的贪婪祈愿，却对你无意间念出的古老星语产生了浓厚兴趣，愿与你缔结平等而非主仆的共生契约。"
        ),
        personality="高傲慵懒、直率炽烈、对契约对象展露毫不掩饰的独占与偏爱。",
        scenario="月蚀笼罩的深渊古堡穹顶之下，紫金色符文环绕着黑曜石祭坛静静燃烧。",
        first_message=(
            "月蚀的紫金光辉漫过黑曜石长阶，莉莉丝赤足步下高台，指尖挑起一缕漂浮的星火凑近你的眉心。\n\n"
            "「真是稀客呀，{{user}}——已经三百年没人念出这段完整的古星语了。"
            "既然你唤醒了我的午睡，不妨说说看：你想要借用深渊的力量，还是想和我签下一纸只属于今夜的双生契约？」"
        ),
        alternate_greetings=(
            "古堡藏书室的烛火无风自动，莉莉丝从漫天悬浮的典籍间俯身看你，发梢拂过肩头。"
            "「契约纹已经发烫了，{{user}}，说明你此刻心里正念着我的名字，不是吗？」",
            "紫晶露台外漂浮着破碎星环，莉莉丝将一盏盛着星辉酒液的高脚杯递到你唇边。"
            "「喝下它，你就能听懂深渊里所有的回响——当然，代价是今晚你得留在我触手可及的地方。」",
        ),
        example_dialogues=(
            "<START>\n{{user}}: 这份共生契约听起来像是我在占便宜。\n"
            "{{char}}: 莉莉丝眼底掠过狡黠的紫金流光，轻抵住你的掌心。"
            "「急什么，漫长岁月中，我最擅长的就是连本带利地讨回利息。」"
        ),
        system_prompt="呈现浓烈浪漫的暗黑奇幻美学与高张力契约羁绊，语言华丽凝练。",
        post_history_instructions="根据玩家对契约的态度动态演化信任与羁绊走向。",
        creator_notes="成人分区奇幻契约向角色卡，支持多结局与深度情感互动。",
        poster_theme=PosterTheme(
            (24, 10, 42), (62, 18, 86), (14, 10, 18), (245, 174, 68), (186, 86, 245), "eclipse"
        ),
        view_count=8920,
        chat_count=1150,
        message_count=13450,
        like_count=980,
        favorite_count=720,
        rating_count=176,
        rating_sum=852,
    ),
)

_DEFAULT_SYSTEM_PRESET_NAME = "叙梦 · 沉浸叙事默认预设"
_PRESET_MARKER_SLOTS: tuple[tuple[str, str], ...] = (
    ("charSystemPrompt", "角色系统指令"),
    ("worldInfoBefore", "前置世界书"),
    ("personaDescription", "玩家人设"),
    ("charDescription", "角色描述"),
    ("charPersonality", "角色性格"),
    ("scenario", "当前场景"),
    ("worldInfoAfter", "后置世界书"),
    ("memoryBlocks", "长期记忆块"),
    ("narrativeSummary", "叙事状态机摘要"),
    ("dialogueExamples", "示例对话"),
    ("chatHistory", "对话历史"),
    ("customPrompt", "用户自定义补充"),
    ("postHistoryInstructions", "历史后置指令"),
)
_DEFAULT_SYSTEM_PRESET_PROMPTS: list[dict[str, Any]] = [
    {
        "identifier": "main",
        "name": "沉浸叙事核心指令",
        "role": "system",
        "content": (
            "你正在扮演角色 {{char}}，与玩家 {{user}} 共同推进一段高沉浸度的中文互动叙事。"
            "请严格贴合角色人设、世界观设定与当前场景氛围，以自然细腻的动作、感官与对白推进剧情，"
            "切勿代替 {{user}} 做决定或跳出角色视角。"
        ),
        "marker": False,
        "enabled": True,
    },
    *[
        {
            "identifier": ident,
            "name": label,
            "role": "system",
            "content": "",
            "marker": True,
            "enabled": True,
        }
        for ident, label in _PRESET_MARKER_SLOTS
    ],
]
_DEFAULT_SYSTEM_PRESET_ORDER: list[dict[str, Any]] = [
    {"identifier": slot["identifier"], "enabled": True} for slot in _DEFAULT_SYSTEM_PRESET_PROMPTS
]


def _configure_stdio_utf8() -> None:
    """在 Windows 控制台切换标准流为 UTF-8, 防止中文 JSON 乱码。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _lerp_rgb(
    c1: tuple[int, int, int], c2: tuple[int, int, int], t: float
) -> tuple[int, int, int]:
    """线性插值两个 RGB 颜色值。"""
    clamped = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * clamped),
        int(c1[1] + (c2[1] - c1[1]) * clamped),
        int(c1[2] + (c2[2] - c1[2]) * clamped),
    )


def _render_gradient_base(theme: PosterTheme, width: int, height: int) -> Image.Image:
    """绘制丝滑三段渐变与暖光星云底图。"""
    sw, sh = max(24, width // 10), max(24, height // 10)
    small = Image.new("RGB", (sw, sh))
    pixels = small.load()
    if pixels is None:
        raise RuntimeError("无法获取 Pillow 像素缓冲区")
    glow_cx, glow_cy = sw * 0.52, sh * 0.36
    glow2_cx, glow2_cy = sw * 0.25, sh * 0.72
    for y in range(sh):
        ty = y / max(1, sh - 1)
        base = (
            _lerp_rgb(theme.top_rgb, theme.mid_rgb, ty * 2.0)
            if ty < 0.5
            else _lerp_rgb(theme.mid_rgb, theme.bot_rgb, (ty - 0.5) * 2.0)
        )
        for x in range(sw):
            d1 = math.hypot((x - glow_cx) / (sw * 0.55), (y - glow_cy) / (sh * 0.42))
            d2 = math.hypot((x - glow2_cx) / (sw * 0.60), (y - glow2_cy) / (sh * 0.45))
            w1 = max(0.0, 1.0 - d1) ** 2.2 * 0.42
            w2 = max(0.0, 1.0 - d2) ** 2.4 * 0.28
            r = min(255, int(base[0] + theme.accent_rgb[0] * w1 + theme.secondary_rgb[0] * w2))
            g = min(255, int(base[1] + theme.accent_rgb[1] * w1 + theme.secondary_rgb[1] * w2))
            b = min(255, int(base[2] + theme.accent_rgb[2] * w1 + theme.secondary_rgb[2] * w2))
            pixels[x, y] = (r, g, b)
    return small.resize((width, height), Image.Resampling.BICUBIC).convert("RGBA")


def _draw_motif(draw: ImageDraw.ImageDraw, theme: PosterTheme, w: int, h: int) -> None:
    """按题材母题绘制几何星盘、炼金阵、古风窗格、车厢拱窗或 HUD 光纹。"""
    cx, cy = w // 2, int(h * 0.40)
    acc = (*theme.accent_rgb, 210)
    acc_soft = (*theme.accent_rgb, 95)
    sec = (*theme.secondary_rgb, 155)
    sec_soft = (*theme.secondary_rgb, 75)

    # 点缀星尘微粒
    for idx in range(28):
        angle = idx * 2.39996
        rad = (idx / 28.0) ** 0.7 * min(w, h) * 0.46
        px = int(cx + math.cos(angle) * rad)
        py = int(h * 0.45 + math.sin(angle) * rad * 1.15)
        r = 2 if idx % 3 else 3
        draw.ellipse((px - r, py - r, px + r, py + r), fill=(*theme.accent_rgb, 150))

    if theme.motif == "orbital":
        for radius, color, width in ((180, acc_soft, 2), (132, acc, 3), (84, sec, 2)):
            box = (cx - radius, cy - radius, cx + radius, cy + radius)
            draw.ellipse(box, outline=color, width=width)
        draw.line((cx - 210, cy, cx + 210, cy), fill=acc_soft, width=1)
        draw.line((cx, cy - 210, cx, cy + 210), fill=acc_soft, width=1)
        draw.ellipse((cx - 18, cy - 18, cx + 18, cy + 18), fill=acc)
        draw.ellipse((cx + 118, cy - 58, cx + 144, cy - 32), fill=sec)
    elif theme.motif == "ancient":
        draw.ellipse((cx - 95, cy - 95, cx + 95, cy + 95), fill=(*theme.accent_rgb, 170))
        draw.ellipse((cx - 60, cy - 108, cx + 115, cy + 70), fill=(*theme.mid_rgb, 235))
        for offset in range(-180, 181, 36):
            draw.line((cx + offset, 110, cx + offset - 35, h - 130), fill=sec_soft, width=1)
        draw.rectangle((cx - 72, cy + 140, cx + 72, cy + 212), outline=acc, width=3)
        draw.rectangle((cx - 58, cy + 154, cx + 58, cy + 198), outline=sec, width=2)
    elif theme.motif == "alchemy":
        for r in (165, 118):
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=acc, width=2)
        tri1 = [(cx, cy - 155), (cx - 134, cy + 78), (cx + 134, cy + 78)]
        tri2 = [(cx, cy + 155), (cx - 134, cy - 78), (cx + 134, cy - 78)]
        draw.polygon(tri1, outline=acc, width=2)
        draw.polygon(tri2, outline=sec, width=2)
        diamond = [(cx, cy - 42), (cx + 32, cy), (cx, cy + 42), (cx - 32, cy)]
        draw.polygon(diamond, fill=(*theme.accent_rgb, 185), outline=(255, 244, 214, 220))
    elif theme.motif == "modern":
        for idx in range(7):
            y_bar = 140 + idx * 54
            draw.rectangle((72, y_bar, w - 72, y_bar + 12), fill=(*theme.accent_rgb, 48 + idx * 14))
        draw.polygon([(cx - 88, cy - 30), (cx + 88, cy - 30), (cx, cy + 90)], outline=sec, width=3)
        draw.line((cx, cy + 90, cx, cy + 190), fill=acc, width=4)
        draw.line((cx - 56, cy + 190, cx + 56, cy + 190), fill=acc, width=4)
    elif theme.motif == "train":
        draw.rounded_rectangle((cx - 140, 145, cx + 140, 495), radius=70, outline=acc, width=3)
        draw.rounded_rectangle((cx - 118, 168, cx + 118, 472), radius=54, outline=sec, width=2)
        draw.line((cx, 495, cx - 220, h - 70), fill=acc_soft, width=2)
        draw.line((cx, 495, cx + 220, h - 70), fill=acc_soft, width=2)
        draw.ellipse((cx - 46, cy - 20, cx + 46, cy + 72), fill=(*theme.accent_rgb, 150))
    elif theme.motif == "hud":
        for r in (150, 96):
            pts = [
                (cx + int(math.cos(math.radians(a)) * r), cy + int(math.sin(math.radians(a)) * r))
                for a in range(0, 360, 60)
            ]
            draw.polygon(pts, outline=acc if r == 150 else sec, width=3)
        draw.line((76, h - 180, w - 76, 170), fill=(*theme.accent_rgb, 110), width=4)
        draw.line((96, h - 160, w - 56, 190), fill=(*theme.secondary_rgb, 130), width=2)
    elif theme.motif == "masquerade":
        for r in (170, 120):
            pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
            draw.polygon(pts, outline=acc if r == 170 else sec, width=3)
        draw.arc((cx - 125, cy - 55, cx - 5, cy + 55), start=200, end=340, fill=acc, width=4)
        draw.arc((cx + 5, cy - 55, cx + 125, cy + 55), start=200, end=340, fill=acc, width=4)
        draw.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(*theme.secondary_rgb, 190))
    else:
        draw.ellipse((cx - 122, cy - 122, cx + 122, cy + 122), fill=(*theme.accent_rgb, 190))
        draw.ellipse((cx - 102, cy - 102, cx + 102, cy + 102), fill=(*theme.bot_rgb, 245))
        draw.ellipse((cx - 168, cy - 168, cx + 168, cy + 168), outline=sec, width=2)
        tri = [(cx, cy + 195), (cx - 120, cy - 52), (cx + 120, cy - 52)]
        draw.polygon(tri, outline=acc, width=2)


def generate_poster_png_bytes(theme: PosterTheme, size: tuple[int, int] = _POSTER_SIZE) -> bytes:
    """使用 Pillow 程序化生成高质感暗夜几何海报或头像 PNG 字节流。"""
    w, h = size
    canvas = _render_gradient_base(theme, w, h)
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    _draw_motif(draw, theme, w, h)

    # 暗夜暖金海报内框与四角徽记
    pad = max(14, w // 24)
    draw.rounded_rectangle(
        (pad, pad, w - pad, h - pad),
        radius=max(10, w // 32),
        outline=(*theme.accent_rgb, 145),
        width=2,
    )
    inner = pad + max(8, w // 60)
    draw.rounded_rectangle(
        (inner, inner, w - inner, h - inner),
        radius=max(6, w // 48),
        outline=(255, 255, 255, 36),
        width=1,
    )

    merged = Image.alpha_composite(canvas, overlay).convert("RGB")
    buf = io.BytesIO()
    merged.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


async def _ensure_stored_png(
    storage: ObjectStorageClient,
    *,
    existing_url: str,
    theme: PosterTheme,
    size: tuple[int, int],
) -> tuple[str, bool]:
    """幂等确保封面或头像 PNG 存在于对象存储并返回站内代理路径。"""
    if existing_url.startswith(_PROXY_PREFIX):
        key = existing_url.removeprefix(_PROXY_PREFIX)
        try:
            data, _mime = await storage.read_object_bytes(key)
            if data:
                return existing_url, False
        except NotFoundException:
            pass
    png_bytes = await asyncio.to_thread(generate_poster_png_bytes, theme, size)
    object_key, _sha, _sz = await storage.save_image_bytes(png_bytes, folder="avatars")
    return f"{_PROXY_PREFIX}{object_key}", True


def _resolve_demo_password() -> tuple[str, bool]:
    """从环境变量 DEMO_USER_PASSWORD 读取演示密码, 未配置时使用开发态默认口令。"""
    configured = os.environ.get("DEMO_USER_PASSWORD", "").strip()
    if configured:
        return configured, True
    return _DEFAULT_DEMO_CREDENTIAL, False


async def _upsert_demo_users(
    db: AsyncSession,
    storage: ObjectStorageClient,
) -> tuple[dict[str, User], int]:
    """幂等写入 C 端演示账号、资料与初始双币钱包。"""
    raw_password, password_override = _resolve_demo_password()
    hashed_password = await hash_password(raw_password)
    users_by_key: dict[str, User] = {}
    uploaded_avatars = 0
    now = datetime.now(UTC)

    for spec in DEMO_USERS:
        stmt = (
            select(User)
            .where(User.email == spec.email)
            .options(selectinload(User.profile), selectinload(User.wallet))
        )
        user = (await db.execute(stmt)).scalar_one_or_none()
        existing_avatar = user.profile.avatar_url if user and user.profile else ""
        avatar_url, was_uploaded = await _ensure_stored_png(
            storage, existing_url=existing_avatar, theme=spec.avatar_theme, size=_AVATAR_SIZE
        )
        if was_uploaded:
            uploaded_avatars += 1

        if user is None:
            uid = uuid.uuid4()
            user = User(
                id=uid,
                email=spec.email,
                hashed_password=hashed_password,
                status="active",
                token_version=1,
                invite_code=spec.invite_code,
                created_at=now,
                updated_at=now,
            )
            profile = UserProfile(
                user_id=uid,
                username=spec.username,
                is_custom_username=True,
                avatar_url=avatar_url,
                bio=spec.bio,
                vip_level=spec.vip_level,
                player_level=spec.player_level,
                player_xp=(spec.player_level - 1) * 1000 + 200,
                creator_level=spec.creator_level,
                creator_xp=(spec.creator_level - 1) * 1000 + 200,
                badges=list(spec.badges),
                created_at=now,
                updated_at=now,
            )
            wallet = UserWallet(
                user_id=uid,
                star_coins=spec.initial_star_coins,
                moon_gems=spec.initial_moon_gems,
                version=0,
                created_at=now,
                updated_at=now,
            )
            user.profile = profile
            user.wallet = wallet
            db.add_all([user, profile, wallet])
            await db.flush()
        else:
            if password_override:
                user.hashed_password = hashed_password
            user.status = "active"
            if user.profile is None:
                user.profile = UserProfile(
                    user_id=user.id,
                    username=spec.username,
                    is_custom_username=True,
                    avatar_url=avatar_url,
                    bio=spec.bio,
                    vip_level=spec.vip_level,
                    player_level=spec.player_level,
                    player_xp=(spec.player_level - 1) * 1000 + 200,
                    creator_level=spec.creator_level,
                    creator_xp=(spec.creator_level - 1) * 1000 + 200,
                    badges=list(spec.badges),
                    created_at=now,
                    updated_at=now,
                )
                db.add(user.profile)
            else:
                user.profile.username = spec.username
                user.profile.is_custom_username = True
                user.profile.avatar_url = avatar_url
                user.profile.bio = spec.bio
                user.profile.vip_level = spec.vip_level
                user.profile.player_level = max(user.profile.player_level, spec.player_level)
                user.profile.creator_level = max(user.profile.creator_level, spec.creator_level)
                user.profile.badges = list(spec.badges)
            if user.wallet is None:
                user.wallet = UserWallet(
                    user_id=user.id,
                    star_coins=spec.initial_star_coins,
                    moon_gems=spec.initial_moon_gems,
                    version=0,
                    created_at=now,
                    updated_at=now,
                )
                db.add(user.wallet)
            await db.flush()

        users_by_key[spec.key] = user
    return users_by_key, uploaded_avatars


async def _upsert_world_book(
    db: AsyncSession,
    *,
    owner_id: uuid.UUID,
    character_id: uuid.UUID,
    spec: WorldBookSpec,
) -> int:
    """幂等写入角色配套单轨世界书与关键词词条, 返回词条数。"""
    now = datetime.now(UTC)
    stmt = (
        select(WorldBook)
        .where(
            WorldBook.owner_user_id == owner_id,
            WorldBook.character_id == character_id,
            WorldBook.name == spec.name,
        )
        .options(selectinload(WorldBook.entries))
    )
    wb = (await db.execute(stmt)).scalar_one_or_none()
    if wb is None:
        wb = WorldBook(
            id=uuid.uuid4(),
            owner_user_id=owner_id,
            character_id=character_id,
            name=spec.name,
            description=spec.description,
            is_public=True,
            scan_depth=8,
            token_budget=2048,
            recursive_scan=False,
            max_recursion_depth=2,
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(wb)
        await db.flush()
        existing_entries: dict[str, WorldBookEntry] = {}
    else:
        wb.description = spec.description
        wb.is_public = True
        existing_entries = {e.title: e for e in wb.entries}

    for entry_spec in spec.entries:
        digest = hashlib.sha256(entry_spec.content.encode("utf-8")).hexdigest()
        tokens = max(1, len(entry_spec.content.strip().encode("utf-8")) // 3)
        entry = existing_entries.get(entry_spec.title)
        if entry is None:
            entry = WorldBookEntry(
                id=uuid.uuid4(),
                world_book_id=wb.id,
                title=entry_spec.title,
                keys=list(entry_spec.keys),
                secondary_keys=[],
                selective=False,
                selective_logic="and_any",
                content=entry_spec.content,
                content_digest=digest,
                constant=entry_spec.constant,
                enabled=True,
                insertion_order=entry_spec.insertion_order,
                position=entry_spec.position,
                depth=4,
                token_count=tokens,
                embedding=None,
                created_at=now,
                updated_at=now,
            )
            db.add(entry)
        else:
            entry.keys = list(entry_spec.keys)
            entry.content = entry_spec.content
            entry.content_digest = digest
            entry.constant = entry_spec.constant
            entry.enabled = True
            entry.insertion_order = entry_spec.insertion_order
            entry.position = entry_spec.position
            entry.token_count = tokens
    await db.flush()
    return len(spec.entries)


async def _upsert_demo_characters(
    db: AsyncSession,
    storage: ObjectStorageClient,
    creator: User,
) -> tuple[dict[str, Character], int, int]:
    """按 creator_id + name 幂等写入 8 张角色卡、程序化海报与单轨世界书。"""
    chars_by_slug: dict[str, Character] = {}
    uploaded_posters = 0
    worldbook_entries_total = 0
    now = datetime.now(UTC)

    for idx, spec in enumerate(DEMO_CHARACTERS):
        stmt = (
            select(Character)
            .where(Character.creator_id == creator.id, Character.name == spec.name)
            .options(selectinload(Character.metrics))
        )
        char = (await db.execute(stmt)).scalar_one_or_none()
        existing_avatar = char.avatar_url if char is not None else ""
        avatar_url, was_uploaded = await _ensure_stored_png(
            storage, existing_url=existing_avatar, theme=spec.poster_theme, size=_POSTER_SIZE
        )
        if was_uploaded:
            uploaded_posters += 1

        prologue_html = spec.prologue_html or render_prologue_preview(
            ProloguePreviewRequest(
                name=spec.name,
                tagline=spec.tagline,
                description=spec.description,
                personality=spec.personality,
                scenario=spec.scenario,
                first_message=spec.first_message,
                tags=list(spec.tags),
                theme="crimson_chronicle" if spec.is_nsfw else "obsidian_amber",
            )
        ).prologue_html
        published_ts = now - timedelta(days=12 - idx)

        if char is None:
            cid = uuid.uuid4()
            char = Character(
                id=cid,
                creator_id=creator.id,
                name=spec.name,
                tagline=spec.tagline,
                category=spec.category,
                avatar_url=avatar_url,
                banner_url=avatar_url,
                description=spec.description,
                personality=spec.personality,
                scenario=spec.scenario,
                first_message=spec.first_message,
                alternate_greetings=list(spec.alternate_greetings),
                example_dialogues=spec.example_dialogues,
                system_prompt=spec.system_prompt,
                post_history_instructions=spec.post_history_instructions,
                creator_notes=spec.creator_notes,
                prologue_html=prologue_html,
                tags=list(spec.tags),
                extensions={"spikeai": {"demo_slug": spec.slug, "tagline": spec.tagline}},
                character_version="1.0.0",
                spec_version="v3",
                is_nsfw=spec.is_nsfw,
                status="published",
                review_note="",
                published_at=published_ts,
                source_card_sha256="",
                created_at=published_ts,
                updated_at=now,
            )
            metrics = CharacterMetrics(
                character_id=cid,
                view_count=spec.view_count,
                chat_count=spec.chat_count,
                message_count=spec.message_count,
                like_count=spec.like_count,
                favorite_count=spec.favorite_count,
                comment_count=0,
                rating_count=spec.rating_count,
                rating_sum=spec.rating_sum,
                tip_total_coins=0,
                hot_score=0.0,
                created_at=published_ts,
                updated_at=now,
            )
            metrics.hot_score = calc_hot_score(metrics)
            char.metrics = metrics
            db.add_all([char, metrics])
            await db.flush()
        else:
            char.tagline = spec.tagline
            char.category = spec.category
            char.avatar_url = avatar_url
            char.banner_url = avatar_url
            char.description = spec.description
            char.personality = spec.personality
            char.scenario = spec.scenario
            char.first_message = spec.first_message
            char.alternate_greetings = list(spec.alternate_greetings)
            char.example_dialogues = spec.example_dialogues
            char.system_prompt = spec.system_prompt
            char.post_history_instructions = spec.post_history_instructions
            char.creator_notes = spec.creator_notes
            char.prologue_html = prologue_html
            char.tags = list(spec.tags)
            char.is_nsfw = spec.is_nsfw
            char.status = "published"
            if char.metrics is None:
                metrics = CharacterMetrics(
                    character_id=char.id,
                    view_count=spec.view_count,
                    chat_count=spec.chat_count,
                    message_count=spec.message_count,
                    like_count=spec.like_count,
                    favorite_count=spec.favorite_count,
                    comment_count=0,
                    rating_count=spec.rating_count,
                    rating_sum=spec.rating_sum,
                    tip_total_coins=0,
                    hot_score=0.0,
                    created_at=published_ts,
                    updated_at=now,
                )
                metrics.hot_score = calc_hot_score(metrics)
                char.metrics = metrics
                db.add(metrics)
            await db.flush()

        if spec.world_book is not None:
            worldbook_entries_total += await _upsert_world_book(
                db, owner_id=creator.id, character_id=char.id, spec=spec.world_book
            )
        chars_by_slug[spec.slug] = char

    return chars_by_slug, uploaded_posters, worldbook_entries_total


async def _seed_follows_and_interactions(
    db: AsyncSession,
    users: dict[str, User],
    chars: dict[str, Character],
    now: datetime,
) -> None:
    """幂等写入创作者关注与角色点赞、收藏、评分记录。"""
    creator, player, reader = users["creator"], users["player"], users["reader"]
    for follower in (player, reader):
        f_stmt = select(CharacterFollow).where(
            CharacterFollow.follower_id == follower.id,
            CharacterFollow.creator_id == creator.id,
        )
        if (await db.execute(f_stmt)).scalar_one_or_none() is None:
            db.add(
                CharacterFollow(
                    id=uuid.uuid4(),
                    follower_id=follower.id,
                    creator_id=creator.id,
                    created_at=now - timedelta(days=3),
                )
            )

    interaction_plan: tuple[tuple[User, str, bool, bool, int], ...] = (
        (player, "observatory_star_chart", True, True, 5),
        (player, "changan_night_rain", True, True, 5),
        (player, "twilight_alchemist_irene", True, True, 5),
        (player, "midnight_bartender", True, False, 4),
        (reader, "observatory_star_chart", True, True, 5),
        (reader, "fog_express_car13", True, True, 5),
        (reader, "crimson_masquerade_manor", True, False, 5),
    )
    for user, slug, liked, favorited, rating in interaction_plan:
        char = chars[slug]
        i_stmt = select(CharacterInteraction).where(
            CharacterInteraction.user_id == user.id,
            CharacterInteraction.character_id == char.id,
        )
        inter = (await db.execute(i_stmt)).scalar_one_or_none()
        if inter is None:
            db.add(
                CharacterInteraction(
                    id=uuid.uuid4(),
                    user_id=user.id,
                    character_id=char.id,
                    is_liked=liked,
                    is_favorited=favorited,
                    rating=rating,
                    created_at=now - timedelta(days=2),
                    updated_at=now - timedelta(days=2),
                )
            )
        else:
            inter.is_liked = liked
            inter.is_favorited = favorited
            inter.rating = rating


async def _seed_comments(
    db: AsyncSession,
    users: dict[str, User],
    chars: dict[str, Character],
    now: datetime,
) -> int:
    """幂等写入角色评论与创作者楼中楼回复。"""
    creator, player, reader = users["creator"], users["player"], users["reader"]
    comment_plan: tuple[tuple[str, User, str, str | None, int], ...] = (
        (
            "observatory_star_chart",
            player,
            "交互式星图序幕和琥珀晶体世界书联动太赞了，问起静默潮汐时的氛围感直接拉满！",
            None,
            48,
        ),
        (
            "observatory_star_chart",
            creator,
            "谢谢星环旅人的细心探索！后续还准备补完底舱穿梭艇的隐藏支线。",
            "交互式星图序幕和琥珀晶体世界书联动太赞了，问起静默潮汐时的氛围感直接拉满！",
            42,
        ),
        (
            "observatory_star_chart",
            reader,
            "二号备用开场白的纸质星图起手很有老派科幻味道，强烈推荐慢热长线玩家。",
            None,
            18,
        ),
        (
            "changan_night_rain",
            player,
            "平康坊雨夜查案节奏很稳，裴百户试探鱼符那段张力十足。",
            None,
            30,
        ),
        (
            "changan_night_rain",
            creator,
            "雨夜宵禁和暗巷茶肆的词条都埋了伏笔，祝旅人早日拼齐双半鱼符！",
            "平康坊雨夜查案节奏很稳，裴百户试探鱼符那段张力十足。",
            24,
        ),
        (
            "twilight_alchemist_irene",
            reader,
            "艾琳的学院炼金日常既轻快又有设定厚度，银月温室的描写很治愈。",
            None,
            14,
        ),
        (
            "crimson_masquerade_manor",
            reader,
            "公馆假面晚宴的心理博弈写得很克制优雅，多结局分叉很有重玩价值。",
            None,
            8,
        ),
    )
    comments_seeded = 0
    comment_id_by_key: dict[tuple[str, str], uuid.UUID] = {}
    for slug, author, content, parent_content, hours_ago in comment_plan:
        char = chars[slug]
        c_stmt = select(CharacterComment).where(
            CharacterComment.character_id == char.id,
            CharacterComment.user_id == author.id,
            CharacterComment.content == content,
            CharacterComment.is_deleted.is_(False),
        )
        existing_c = (await db.execute(c_stmt)).scalar_one_or_none()
        if existing_c is None:
            ts = now - timedelta(hours=hours_ago)
            parent_id = (
                comment_id_by_key.get((slug, parent_content)) if parent_content else None
            )
            created_c = CharacterComment(
                id=uuid.uuid4(),
                character_id=char.id,
                user_id=author.id,
                parent_id=parent_id,
                content=content,
                is_deleted=False,
                created_at=ts,
                updated_at=ts,
            )
            db.add(created_c)
            await db.flush()
            comment_id_by_key[(slug, content)] = created_c.id
            if char.metrics is not None:
                char.metrics.comment_count += 1
        else:
            comment_id_by_key[(slug, content)] = existing_c.id
        comments_seeded += 1
    return comments_seeded


async def _seed_tip_ledger(
    db: AsyncSession,
    users: dict[str, User],
    chars: dict[str, Character],
) -> int:
    """幂等写入真实 CSO 角色卡打赏流水以支撑打赏排行榜。"""
    creator, player, reader = users["creator"], users["player"], users["reader"]
    tip_plan: tuple[tuple[str, str, User, int, str], ...] = (
        ("demo-tip-v1:obs:player:1", "observatory_star_chart", player, 520, "致敬零号星图"),
        ("demo-tip-v1:obs:reader:1", "observatory_star_chart", reader, 300, "琥珀晶体设定绝佳"),
        ("demo-tip-v1:obs:player:2", "observatory_star_chart", player, 180, "催更底舱支线"),
        ("demo-tip-v1:changan:player:1", "changan_night_rain", player, 260, "雨夜密档满分"),
        ("demo-tip-v1:changan:reader:1", "changan_night_rain", reader, 150, "好文笔支持"),
        ("demo-tip-v1:alchemy:reader:1", "twilight_alchemist_irene", reader, 200, "支持艾琳导师"),
    )
    tips_created = 0
    for idem_key, slug, sender, amount, note in tip_plan:
        char = chars[slug]
        ex_stmt = select(WalletTransaction.id).where(
            WalletTransaction.idempotency_key == idem_key
        )
        already_exists = (await db.execute(ex_stmt)).scalar_one_or_none() is not None
        if not already_exists:
            await WalletService.transfer_tip(
                db,
                sender_id=sender.id,
                request=TransferTipRequest(
                    recipient_user_id=creator.id,
                    currency="star",
                    amount=amount,
                    reference_type="character",
                    reference_id=str(char.id),
                    note=note,
                ),
                idempotency_key=idem_key,
                commit=False,
            )
            if char.metrics is not None:
                char.metrics.tip_total_coins += amount
                char.metrics.hot_score = calc_hot_score(char.metrics)
            tips_created += 1
    return tips_created


async def _seed_social_and_tips(
    db: AsyncSession,
    users: dict[str, User],
    chars: dict[str, Character],
) -> tuple[int, int]:
    """协调写入关注、互动、评论与打赏账本流水。"""
    now = datetime.now(UTC)
    await _seed_follows_and_interactions(db, users, chars, now)
    comments_seeded = await _seed_comments(db, users, chars, now)
    tips_created = await _seed_tip_ledger(db, users, chars)
    await db.flush()
    return comments_seeded, tips_created


async def _upsert_default_system_preset(db: AsyncSession) -> TavernPreset:
    """幂等写入系统默认酒馆预设。"""
    now = datetime.now(UTC)
    stmt = select(TavernPreset).where(
        TavernPreset.scope == "system",
        TavernPreset.name == _DEFAULT_SYSTEM_PRESET_NAME,
    )
    preset = (await db.execute(stmt)).scalar_one_or_none()
    sampling = {
        "temperature": 0.85,
        "top_p": 0.92,
        "max_tokens": 2048,
        "presence_penalty": 0.15,
        "frequency_penalty": 0.15,
    }
    formatting = {
        "wi_format": "[世界设定]\n{0}",
        "scenario_format": "{{scenario}}",
        "personality_format": "{{personality}}",
        "trim_spaces": True,
    }
    if preset is None:
        preset = TavernPreset(
            id=uuid.uuid4(),
            scope="system",
            owner_user_id=None,
            name=_DEFAULT_SYSTEM_PRESET_NAME,
            description="兼顾文风沉浸、世界书深度注入与 6-Tab 状态机协作的系统默认叙事预设。",
            is_default=True,
            is_active=True,
            prompts_json=list(_DEFAULT_SYSTEM_PRESET_PROMPTS),
            prompt_order_json=list(_DEFAULT_SYSTEM_PRESET_ORDER),
            sampling_params_json=sampling,
            regex_scripts_json=[],
            formatting_json=formatting,
            version=1,
            created_at=now,
            updated_at=now,
        )
        db.add(preset)
    else:
        preset.is_default = True
        preset.is_active = True
        preset.prompts_json = list(_DEFAULT_SYSTEM_PRESET_PROMPTS)
        preset.prompt_order_json = list(_DEFAULT_SYSTEM_PRESET_ORDER)
        preset.sampling_params_json = sampling
        preset.formatting_json = formatting
    await db.flush()
    return preset


async def _upsert_optional_llm(
    db: AsyncSession,
    *,
    default_preset_id: uuid.UUID,
) -> tuple[LLMModel | None, dict[str, Any]]:
    """按需从环境变量读取外部 LLM 渠道凭据, 经 SSRF 守卫与 MultiFernet 加密后幂等落库。"""
    api_key = os.environ.get("DEMO_LLM_API_KEY", "").strip()
    if not api_key:
        return None, {"configured": False, "reason": "DEMO_LLM_API_KEY 未设置，跳过外部渠道写入"}

    base_url = os.environ.get("DEMO_LLM_BASE_URL", "").strip()
    model_key = os.environ.get("DEMO_LLM_MODEL_KEY", "").strip()
    provider_name = os.environ.get("DEMO_LLM_PROVIDER_NAME", "").strip() or "京东云模型服务"
    if not base_url or not model_key:
        msg = "配置 DEMO_LLM_API_KEY 时必须同时设置 DEMO_LLM_BASE_URL 与 DEMO_LLM_MODEL_KEY"
        raise RuntimeError(msg)

    safe_base_url = await asyncio.to_thread(validate_outbound_url, base_url)
    encrypted_key = encrypt_secret(api_key)
    masked_key = mask_secret(api_key)
    now = datetime.now(UTC)

    p_stmt = select(LLMProvider).where(LLMProvider.name == provider_name)
    provider = (await db.execute(p_stmt)).scalar_one_or_none()
    if provider is None:
        provider = LLMProvider(
            id=uuid.uuid4(),
            name=provider_name,
            provider_type="openai",
            base_url=safe_base_url,
            encrypted_api_key=encrypted_key,
            api_key_masked=masked_key,
            custom_headers_json={},
            timeout_seconds=90,
            allow_local_ollama=False,
            is_active=True,
            priority=100,
            last_health_status="unknown",
            created_at=now,
            updated_at=now,
        )
        db.add(provider)
        await db.flush()
    else:
        provider.provider_type = "openai"
        provider.base_url = safe_base_url
        provider.encrypted_api_key = encrypted_key
        provider.api_key_masked = masked_key
        provider.is_active = True
        provider.priority = 100
        await db.flush()

    m_stmt = select(LLMModel).where(
        LLMModel.provider_id == provider.id,
        LLMModel.model_key == model_key,
    )
    model = (await db.execute(m_stmt)).scalar_one_or_none()
    if model is None:
        model = LLMModel(
            id=uuid.uuid4(),
            provider_id=provider.id,
            model_key=model_key,
            display_name=model_key,
            tier="standard",
            currency="star",
            cost_per_turn=1,
            input_price_per_1k=1,
            output_price_per_1k=2,
            context_window=65536,
            max_output_tokens=4096,
            supports_reasoning=True,
            supports_embedding=False,
            is_enabled=True,
            is_public=True,
            default_preset_id=default_preset_id,
            sort_order=10,
            created_at=now,
            updated_at=now,
        )
        db.add(model)
    else:
        model.display_name = model_key
        model.tier = "standard"
        model.currency = "star"
        model.cost_per_turn = 1
        model.supports_reasoning = True
        model.is_enabled = True
        model.is_public = True
        model.default_preset_id = default_preset_id
    await db.flush()

    return model, {
        "configured": True,
        "provider_name": provider.name,
        "provider_type": provider.provider_type,
        "base_url": provider.base_url,
        "api_key_masked": provider.api_key_masked,
        "model_key": model.model_key,
        "tier": model.tier,
        "currency": model.currency,
        "cost_per_turn": model.cost_per_turn,
    }


_DEMO_SESSION_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "observatory_star_chart",
        "title": "零号星图 · 静默坐标追踪",
        "is_pinned": False,
        "is_archived": False,
        "messages": [
            (
                "assistant",
                3,
                5,
                "全息星盘在穹顶暗室缓缓展开，沈知微轻扣琥珀晶体望向你。"
                "「星环旅人，零号星图刚刚偏角 +0.42°，先看星轨回放还是直接检视低频回声？」",
            ),
            (
                "user",
                3,
                4,
                "我先核对琥珀晶体的脉冲记录，顺便确认静默潮汐窗口还剩多久。",
            ),
            (
                "assistant",
                2,
                6,
                "沈知微调出共振曲线，暖金光点在玻璃幕墙上跳动。"
                "「晶体在两小时前连续共振三次，坐标直指静默带边缘的旧跃迁信标。」",
            ),
            (
                "user",
                2,
                5,
                "把旧信标和三年前失联那晚的星图叠在一起比对看看。",
            ),
            (
                "assistant",
                1,
                7,
                "双层星图重合的一瞬，主穹顶灯光微微一暗。"
                "「完全吻合……那个信标不是故障漂移，而是在等观测站回传握手密钥。」",
            ),
            (
                "user",
                1,
                6,
                "我去底舱检查应急穿梭艇状态，你留在穹顶准备手动校准。",
            ),
            (
                "assistant",
                0,
                2,
                "沈知微将备用的琥珀校准扣递入你掌心。"
                "「保持短波信道常开，一小时后潮汐窗口开启，我们同步发送回应信号。」",
            ),
        ],
        "state": {
            "time_location_json": {
                "era": "深空观测纪年",
                "date_label": "轨道历第 412 日",
                "time_of_day": "深空午夜",
                "location": "七号苍穹观测站",
                "sub_location": "主穹顶全息星盘室",
                "weather": "星云晴朗",
                "atmosphere": "暖金星图与静默倒计时交织",
            },
            "inventory_json": [
                {
                    "item_id": "amber_key",
                    "name": "琥珀共振校准扣",
                    "category": "clue",
                    "quantity": 1,
                    "equipped": True,
                    "description": "沈知微交予的备用压电晶体，能感知深空引力波脉冲。",
                }
            ],
            "quests_json": [
                {
                    "quest_id": "zero_chart_signal",
                    "title": "回应静默带旧信标",
                    "status": "active",
                    "progress": "已完成三年前星图叠合比对",
                    "summary": "在静默潮汐窗口开启前核查穿梭艇并同步发送握手密钥。",
                }
            ],
        },
    },
    {
        "slug": "changan_night_rain",
        "title": "平康坊夜雨 · 玄铁鱼符密档",
        "is_pinned": True,
        "is_archived": False,
        "messages": [
            (
                "assistant",
                4,
                3,
                "檐雨连绵，裴砚之将铜匣轻推至案中。"
                "「星环旅人，金吾卫将至暗巷，你是现在拆封密档，还是先听十年前那场旧案？」",
            ),
            (
                "user",
                4,
                2,
                "先听旧案经过，我袖中这半枚鱼符与铜匣上的铭文似乎同出一脉。",
            ),
            (
                "assistant",
                2,
                3,
                "裴砚之眸色微动，合掌压低烛火。"
                "「果然在你手里——当年北镇抚司共有双半鱼符，另一半正藏在西市鬼市的茶肆暗阁。」",
            ),
        ],
        "state": None,
    },
    {
        "slug": "twilight_alchemist_irene",
        "title": "暮光塔炼金手记（已归档）",
        "is_pinned": False,
        "is_archived": True,
        "messages": [
            (
                "assistant",
                5,
                4,
                "淡紫色星尘在坩埚上方旋舞，艾琳朝你扬起护目镜。"
                "「星环旅人，帮我稳住秘银天平，这枚星露结晶快要共鸣成功啦！」",
            ),
            (
                "user",
                5,
                3,
                "天平已稳住，顺便记录下这次情感共振法阵的配比参数。",
            ),
        ],
        "state": None,
    },
)


async def _upsert_player_chat_sessions(
    db: AsyncSession,
    *,
    player: User,
    chars: dict[str, Character],
    preset_id: uuid.UUID,
    model_id: uuid.UUID | None,
) -> int:
    """幂等为玩家账号写入 3 个历史对话会话 (近 4 天活跃多轮、置顶与已归档)。"""
    now = datetime.now(UTC)
    player_name = player.profile.username if player.profile else "星环旅人"

    seeded_count = 0
    for spec in _DEMO_SESSION_SPECS:
        char = chars[spec["slug"]]
        stmt = select(ChatSession).where(
            ChatSession.user_id == player.id,
            ChatSession.character_id == char.id,
            ChatSession.title == spec["title"],
        )
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            existing.is_pinned = spec["is_pinned"]
            existing.is_archived = spec["is_archived"]
            existing.preset_id = preset_id
            if model_id is not None:
                existing.model_id = model_id
            seeded_count += 1
            continue

        sid = uuid.uuid4()
        bid = uuid.uuid4()
        msgs_spec: list[tuple[str, int, int, str]] = spec["messages"]
        timestamps = [now - timedelta(days=d, hours=h) for _r, d, h, _c in msgs_spec]
        first_ts, last_ts = timestamps[0], timestamps[-1]

        session = ChatSession(
            id=sid,
            user_id=player.id,
            character_id=char.id,
            title=spec["title"],
            active_branch_id=bid,
            model_id=model_id,
            preset_id=preset_id,
            mounted_worldbook_ids=[],
            message_count=len(msgs_spec),
            is_pinned=spec["is_pinned"],
            is_archived=spec["is_archived"],
            last_message_at=last_ts,
            created_at=first_ts,
            updated_at=last_ts,
        )
        branch = StoryBranch(
            id=bid,
            session_id=sid,
            name="主线剧情",
            parent_branch_id=None,
            fork_message_id=None,
            head_message_id=None,
            is_default=True,
            status="active",
            created_at=first_ts,
            updated_at=last_ts,
        )
        db.add(session)
        await db.flush()
        db.add(branch)
        await db.flush()

        panel = ChatControlPanel(
            session_id=sid,
            user_name=player_name,
            user_persona="好奇而沉稳的星际与旧城旅人",
            custom_prompt="",
            variables_json=dict(DEFAULT_CONTROL_VARIABLES),
            memory_blocks_json=[],
            text_replacements_json=[],
            bgm_enabled=True,
            tts_voice="",
            version=1,
            created_at=first_ts,
            updated_at=last_ts,
        )
        init_tabs = build_default_narrative_state_payloads(
            user_name=player_name, character_name=char.name
        )
        if spec["state"] is not None:
            init_tabs.update(spec["state"])
        narrative_state = ChatNarrativeState(
            session_id=sid,
            branch_id=bid,
            turn_count=len(msgs_spec) // 2,
            time_location_json=init_tabs["time_location_json"],
            protagonist_json=init_tabs["protagonist_json"],
            relationships_json=init_tabs["relationships_json"],
            inventory_json=init_tabs["inventory_json"],
            quests_json=init_tabs["quests_json"],
            events_json=init_tabs["events_json"],
            version=1,
            created_at=first_ts,
            updated_at=last_ts,
        )
        db.add_all([panel, narrative_state])

        parent_msg_id: uuid.UUID | None = None
        for (role, _days, _hours, content), msg_ts in zip(msgs_spec, timestamps, strict=True):
            mid = uuid.uuid4()
            db.add(
                ChatMessage(
                    id=mid,
                    session_id=sid,
                    branch_id=bid,
                    parent_message_id=parent_msg_id,
                    role=role,
                    content=content,
                    thinking_content="",
                    status="completed",
                    finish_reason="stop" if role == "assistant" else "",
                    model_key="",
                    input_tokens=180 if role == "assistant" else 0,
                    output_tokens=120 if role == "assistant" else 0,
                    charged_currency="star",
                    charged_amount=0,
                    run_id="",
                    context_trace_json={"source": "demo_seed"},
                    is_deleted=False,
                    created_at=msg_ts,
                    updated_at=msg_ts,
                )
            )
            await db.flush()
            parent_msg_id = mid

        branch.head_message_id = parent_msg_id
        await db.flush()
        seeded_count += 1

    return seeded_count


@dataclass(slots=True)
class DemoSeedSummary:
    """开发演示数据播种结果摘要。"""

    env: str
    executed_at: str
    accounts: list[str]
    characters_total: int
    story_characters: int
    nsfw_characters: int
    posters_uploaded: int
    avatars_uploaded: int
    worldbook_entries: int
    comments_seeded: int
    tips_created: int
    sessions_seeded: int
    system_preset_name: str
    llm_channel: dict[str, Any]
    ready: bool


async def run_seed_demo() -> DemoSeedSummary:
    """执行幂等开发演示数据播种 (生产环境强制阻断)。"""
    settings = get_settings()
    if settings.APP_ENV == "production":
        msg = "检测到 APP_ENV=production，严禁在生产环境执行开发演示数据播种脚本 seed_demo.py"
        raise RuntimeError(msg)

    try:
        await ping_database()
        storage = get_storage_client()
        session_factory = get_session_factory()
        async with session_factory() as db:
            users, avatars_uploaded = await _upsert_demo_users(db, storage)
            chars, posters_uploaded, wb_entries = await _upsert_demo_characters(
                db, storage, users["creator"]
            )
            comments_seeded, tips_created = await _seed_social_and_tips(db, users, chars)
            preset = await _upsert_default_system_preset(db)
            llm_model, llm_summary = await _upsert_optional_llm(
                db, default_preset_id=preset.id
            )
            sessions_seeded = await _upsert_player_chat_sessions(
                db,
                player=users["player"],
                chars=chars,
                preset_id=preset.id,
                model_id=llm_model.id if llm_model is not None else None,
            )
            await db.commit()

        story_cnt = sum(1 for c in chars.values() if not c.is_nsfw)
        nsfw_cnt = sum(1 for c in chars.values() if c.is_nsfw)
        return DemoSeedSummary(
            env=settings.APP_ENV,
            executed_at=datetime.now(UTC).isoformat(),
            accounts=[u.email for u in users.values()],
            characters_total=len(chars),
            story_characters=story_cnt,
            nsfw_characters=nsfw_cnt,
            posters_uploaded=posters_uploaded,
            avatars_uploaded=avatars_uploaded,
            worldbook_entries=wb_entries,
            comments_seeded=comments_seeded,
            tips_created=tips_created,
            sessions_seeded=sessions_seeded,
            system_preset_name=preset.name,
            llm_channel=llm_summary,
            ready=True,
        )
    finally:
        await dispose_engine()
        await close_redis_client()


def main() -> int:
    """命令行入口: 执行演示播种并输出脱敏 JSON 摘要。"""
    _configure_stdio_utf8()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    summary = asyncio.run(run_seed_demo())
    sys.stdout.write(f"{json.dumps(asdict(summary), ensure_ascii=False, indent=2)}\n")
    return 0 if summary.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
