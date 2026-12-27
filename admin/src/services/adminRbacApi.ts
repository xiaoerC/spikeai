import { http } from '@/services/http'
import type { ApiSchema } from '@/types/api'

/** 查询多级组织部门树（`GET /api/v1/admin/rbac/departments`）。 */
export async function fetchDepartments(signal?: AbortSignal): Promise<ApiSchema<'DepartmentNode'>[]> {
  const response = await http.get<ApiSchema<'DepartmentNode'>[]>('/admin/rbac/departments', { signal })
  return response.data
}

/** 新建部门（`POST /api/v1/admin/rbac/departments`）。 */
export async function createDepartment(
  payload: ApiSchema<'DepartmentCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'DepartmentNode'>> {
  const response = await http.post<ApiSchema<'DepartmentNode'>>('/admin/rbac/departments', payload, { signal })
  return response.data
}

/** 更新部门信息（`PATCH /api/v1/admin/rbac/departments/{department_id}`）。 */
export async function updateDepartment(
  departmentId: string,
  payload: ApiSchema<'DepartmentUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'DepartmentNode'>> {
  const response = await http.patch<ApiSchema<'DepartmentNode'>>(`/admin/rbac/departments/${departmentId}`, payload, {
    signal,
  })
  return response.data
}

/** 删除部门（`DELETE /api/v1/admin/rbac/departments/{department_id}`）。 */
export async function deleteDepartment(
  departmentId: string,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminActionAck'>> {
  const response = await http.delete<ApiSchema<'AdminActionAck'>>(`/admin/rbac/departments/${departmentId}`, {
    signal,
  })
  return response.data
}

/** 查询全量菜单/按钮/API 权限树（`GET /api/v1/admin/rbac/permissions`）。 */
export async function fetchPermissions(signal?: AbortSignal): Promise<ApiSchema<'PermissionNode'>[]> {
  const response = await http.get<ApiSchema<'PermissionNode'>[]>('/admin/rbac/permissions', { signal })
  return response.data
}

/** 查询动态角色列表（`GET /api/v1/admin/rbac/roles`）。 */
export async function fetchRoles(signal?: AbortSignal): Promise<ApiSchema<'RoleOut'>[]> {
  const response = await http.get<ApiSchema<'RoleOut'>[]>('/admin/rbac/roles', { signal })
  return response.data
}

/** 新建角色并绑定权限集合（`POST /api/v1/admin/rbac/roles`）。 */
export async function createRole(
  payload: ApiSchema<'RoleCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'RoleOut'>> {
  const response = await http.post<ApiSchema<'RoleOut'>>('/admin/rbac/roles', payload, { signal })
  return response.data
}

/** 更新角色与授权权限（`PATCH /api/v1/admin/rbac/roles/{role_id}`）。 */
export async function updateRole(
  roleId: string,
  payload: ApiSchema<'RoleUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'RoleOut'>> {
  const response = await http.patch<ApiSchema<'RoleOut'>>(`/admin/rbac/roles/${roleId}`, payload, { signal })
  return response.data
}

/** 删除非内置系统角色（`DELETE /api/v1/admin/rbac/roles/{role_id}`）。 */
export async function deleteRole(roleId: string, signal?: AbortSignal): Promise<ApiSchema<'AdminActionAck'>> {
  const response = await http.delete<ApiSchema<'AdminActionAck'>>(`/admin/rbac/roles/${roleId}`, { signal })
  return response.data
}

/** 分页查询管理员账号（`GET /api/v1/admin/rbac/users`）。 */
export async function fetchAdminUsers(
  params?: { page?: number; page_size?: number; keyword?: string; status?: string; department_id?: string },
  signal?: AbortSignal,
): Promise<ApiSchema<'PaginatedData_AdminUserOut_'>> {
  const response = await http.get<ApiSchema<'PaginatedData_AdminUserOut_'>>('/admin/rbac/users', { params, signal })
  return response.data
}

/** 新建管理员账号（`POST /api/v1/admin/rbac/users`）。 */
export async function createAdminUser(
  payload: ApiSchema<'AdminUserCreateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminUserOut'>> {
  const response = await http.post<ApiSchema<'AdminUserOut'>>('/admin/rbac/users', payload, { signal })
  return response.data
}

/** 更新管理员账号资料、状态与绑定角色（`PATCH /api/v1/admin/rbac/users/{admin_id}`）。 */
export async function updateAdminUser(
  adminId: string,
  payload: ApiSchema<'AdminUserUpdateRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminUserOut'>> {
  const response = await http.patch<ApiSchema<'AdminUserOut'>>(`/admin/rbac/users/${adminId}`, payload, { signal })
  return response.data
}

/** 重置目标管理员密码（`POST /api/v1/admin/rbac/users/{admin_id}/reset-password`）。 */
export async function resetAdminUserPassword(
  adminId: string,
  payload: ApiSchema<'AdminResetPasswordRequest'>,
  signal?: AbortSignal,
): Promise<ApiSchema<'AdminActionAck'>> {
  const response = await http.post<ApiSchema<'AdminActionAck'>>(
    `/admin/rbac/users/${adminId}/reset-password`,
    payload,
    { signal },
  )
  return response.data
}
