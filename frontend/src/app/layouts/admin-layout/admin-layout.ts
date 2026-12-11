import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { SidebarComponent, SidebarNavItem } from '../../shared/components/sidebar/sidebar';

// Routes are unchanged from the prior "DocuTune" navigation (see docs/product/REBRANDING_MIGRATION.md)
// so existing bookmarks and deep links keep working; only section grouping and labels changed to
// the OmniModel lifecycle vocabulary (docs/product/MODEL_LIFECYCLE.md).
const NAV_ITEMS: SidebarNavItem[] = [
  { section: 'Workspace', label: 'Overview', icon: 'dashboard', route: '/admin/overview' },
  { section: 'Workspace', label: 'Model Hub', icon: 'model', route: '/admin/models' },
  { section: 'Workspace', label: 'Dataset Hub', icon: 'dataset', route: '/admin/datasets' },

  { section: 'Model Engineering', label: 'Model Studio', icon: 'training', route: '/admin/finetuning' },
  { section: 'Model Engineering', label: 'Experiments', icon: 'experiments', route: '/admin/experiments' },
  { section: 'Model Engineering', label: 'Evaluation Lab', icon: 'compare', route: '/admin/comparison' },

  { section: 'Operations', label: 'Model Deployment', icon: 'deployment', route: '/admin/deployments' },
  { section: 'Operations', label: 'Observability', icon: 'observability', route: '/admin/observability' },

  { section: 'Administration', label: 'Users & Access', icon: 'users', route: '/admin/users' },
  { section: 'Administration', label: 'Platform Settings', icon: 'settings', route: '/admin/settings' },
];

@Component({
  selector: 'dt-admin-layout',
  standalone: true,
  imports: [RouterOutlet, SidebarComponent],
  template: `
    <div class="app-shell">
      <dt-sidebar [items]="navItems" workspaceLabel="Admin Workspace" switchLabel="Switch to User App" switchRoute="/app/chat" />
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
export class AdminLayoutComponent {
  navItems = NAV_ITEMS;
}
