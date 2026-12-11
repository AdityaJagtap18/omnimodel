import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { SidebarComponent, SidebarNavItem } from '../../shared/components/sidebar/sidebar';

const NAV_ITEMS: SidebarNavItem[] = [
  { label: 'Chat', icon: 'chat', route: '/app/chat' },
  { label: 'Compare Models', icon: 'compare', route: '/app/compare' },
  { label: 'Knowledge Base', icon: 'documents', route: '/app/documents' },
  { label: 'Chat History', icon: 'history', route: '/app/history' },
];

@Component({
  selector: 'dt-user-layout',
  standalone: true,
  imports: [RouterOutlet, SidebarComponent],
  template: `
    <div class="app-shell">
      <dt-sidebar
        [items]="navItems"
        workspaceLabel="User Workspace"
        [switchLabel]="auth.role() === 'admin' ? 'Switch to Admin' : ''"
        [switchRoute]="auth.role() === 'admin' ? '/admin/overview' : ''"
      />
      <main class="app-shell__content">
        <router-outlet />
      </main>
    </div>
  `,
  styles: [
    `
      .app-shell {
        display: flex;
        height: 100vh;
        width: 100%;
        overflow: hidden;
      }
      .app-shell__content {
        flex: 1;
        overflow-y: auto;
        padding: var(--space-6);
        min-width: 0;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class UserLayoutComponent {
  navItems = NAV_ITEMS;
  constructor(public auth: AuthService) {}
}
