// What each role may do. The server enforces the same rules.
import type { Role, User } from '../api/types'

const PERMISSIONS: Record<string, Role[]> = {
  createPO: ['admin', 'manager'],
  placePO: ['admin', 'manager'],
  cancelPO: ['admin', 'manager'],
  receivePO: ['admin', 'manager'],
  viewTeam: ['admin', 'manager'], // invite and remove employees
  manageTeam: ['admin'], // change roles, invite managers and admins
  manageBilling: ['admin'],
  importData: ['admin'],
  manageOrg: ['admin'],
  applySignals: ['admin', 'manager'],
  refreshSignals: ['admin'],
  manageLocations: ['admin'],
  editData: ['admin', 'manager'],
  editStock: ['admin', 'manager'],
  handleReports: ['admin', 'manager'],
}

export function can(user: User | null, action: keyof typeof PERMISSIONS | string): boolean {
  return !!user && (PERMISSIONS[action] ?? []).includes(user.role)
}

export const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', manager: 'Manager', employee: 'Employee' }

export const ROLE_HELP: Record<Role, string> = {
  admin: 'Everything, including roles, billing, data import and deleting the organization.',
  manager: 'View everything; manage purchase orders, products, costs, suppliers and stock counts; handle team messages; invite and remove employees.',
  employee: 'View everything and send messages to the managers about shortages, damage or delays. Cannot change data.',
}
