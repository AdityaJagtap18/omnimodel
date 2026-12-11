import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { IconComponent } from '../icon/icon';
import { AuthService } from '../../../core/services/auth.service';

export interface SidebarNavItem {
  label: string;
  icon: string;
  route: string;
  section?: string;
}

export interface SidebarNavGroup {
  section: string | undefined;
  items: SidebarNavItem[];
}

@Component({
  selector: 'dt-sidebar',
  standalone: true,
  imports: [RouterLink, RouterLinkActive, IconComponent],
  templateUrl: './sidebar.html',
  styleUrl: './sidebar.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SidebarComponent {
  @Input({ required: true }) items!: SidebarNavItem[];
  @Input() workspaceLabel = 'Workspace';
  @Input() switchLabel = '';
  @Input() switchRoute = '';

  menuOpen = false;

  /** Groups consecutive nav items sharing the same `section` label (items are expected to already
   * be ordered by section; this never re-sorts them). */
  get groupedItems(): SidebarNavGroup[] {
    const groups: SidebarNavGroup[] = [];
    for (const item of this.items) {
      const last = groups[groups.length - 1];
      if (last && last.section === item.section) {
        last.items.push(item);
      } else {
        groups.push({ section: item.section, items: [item] });
      }
    }
    return groups;
  }

  constructor(public auth: AuthService) {}

  toggleMenu(): void {
    this.menuOpen = !this.menuOpen;
  }

  logout(): void {
    this.auth.logout();
  }
}
