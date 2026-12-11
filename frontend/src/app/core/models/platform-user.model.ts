export interface PlatformUser {
  id: string;
  name: string;
  email: string;
  role: 'admin' | 'user';
  status: 'active' | 'invited' | 'deactivated';
  createdAt: string;
}
