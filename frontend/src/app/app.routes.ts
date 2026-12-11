import { Routes } from '@angular/router';
import { authGuard, adminGuard } from './core/guards/auth.guard';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'login' },
  {
    path: 'login',
    loadComponent: () => import('./features/auth/login/login').then((m) => m.LoginComponent),
  },
  {
    path: 'app',
    canActivate: [authGuard],
    loadComponent: () => import('./layouts/user-layout/user-layout').then((m) => m.UserLayoutComponent),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'chat' },
      { path: 'chat', loadComponent: () => import('./features/user/chat/chat').then((m) => m.ChatComponent) },
      { path: 'compare', loadComponent: () => import('./features/user/compare/compare').then((m) => m.CompareComponent) },
      { path: 'documents', loadComponent: () => import('./features/user/documents/documents').then((m) => m.DocumentsComponent) },
      { path: 'history', loadComponent: () => import('./features/user/history/history').then((m) => m.HistoryComponent) },
    ],
  },
  {
    path: 'admin',
    canActivate: [authGuard, adminGuard],
    loadComponent: () => import('./layouts/admin-layout/admin-layout').then((m) => m.AdminLayoutComponent),
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'overview' },
      { path: 'overview', loadComponent: () => import('./features/admin/overview/overview').then((m) => m.OverviewComponent) },
      { path: 'models', loadComponent: () => import('./features/admin/models/models').then((m) => m.ModelsComponent) },
      { path: 'datasets', loadComponent: () => import('./features/admin/datasets/datasets').then((m) => m.DatasetsComponent) },
      { path: 'finetuning', loadComponent: () => import('./features/admin/finetuning/finetuning').then((m) => m.FinetuningComponent) },
      { path: 'experiments', loadComponent: () => import('./features/admin/experiments/experiments').then((m) => m.ExperimentsComponent) },
      { path: 'comparison', loadComponent: () => import('./features/admin/comparison/comparison').then((m) => m.ComparisonComponent) },
      { path: 'observability', loadComponent: () => import('./features/admin/observability/observability').then((m) => m.ObservabilityComponent) },
      { path: 'deployments', loadComponent: () => import('./features/admin/deployments/deployments').then((m) => m.DeploymentsComponent) },
      { path: 'users', loadComponent: () => import('./features/admin/users/users').then((m) => m.UsersComponent) },
      { path: 'settings', loadComponent: () => import('./features/admin/settings/settings').then((m) => m.SettingsComponent) },
    ],
  },
  { path: '**', redirectTo: 'login' },
];
