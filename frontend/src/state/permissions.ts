// What each role may do. The server enforces the same rules.
import type { Role, User } from '../api/types'

const PERMISSIONS: Record<string, Role[]> = {
  createPO: ['admin', 'buyer'],
  placePO: ['admin', 'buyer'],
  cancelPO: ['admin', 'buyer'],
  receivePO: ['admin', 'buyer', 'warehouse'],
  manageTeam: ['admin'],
  manageBilling: ['admin'],
  importData: ['admin'],
  manageOrg: ['admin'],
  applySignals: ['admin', 'buyer'],
  refreshSignals: ['admin'],
  manageLocations: ['admin'],
  editData: ['admin', 'buyer'],
  editStock: ['admin', 'buyer', 'warehouse'],
}

export function can(user: User | null, action: keyof typeof PERMISSIONS | string): boolean {
  return !!user && (PERMISSIONS[action] ?? []).includes(user.role)
}

export const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', buyer: 'Buyer', warehouse: 'Warehouse' }

export const ROLE_HELP: Record<Role, string> = {
  admin: 'Everything, including team, billing, data import and deleting the organization.',
  buyer: 'View everything; create, place, cancel and receive purchase orders; change products, costs, suppliers and stock counts.',
  warehouse: 'View everything; mark purchase orders as received and correct stock counts.',
}
