import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { StatusBadgeComponent } from '../../../shared/components/status-badge/status-badge';
import { DataTableComponent } from '../../../shared/components/data-table/data-table';
import { ModalComponent } from '../../../shared/components/modal/modal';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { UserAdminService } from '../../../core/services/user-admin.service';

@Component({
  selector: 'dt-users',
  standalone: true,
  imports: [
    PageHeaderComponent,
    ButtonComponent,
    IconComponent,
    StatusBadgeComponent,
    DataTableComponent,
    ModalComponent,
    LoadingComponent,
    ErrorBannerComponent,
  ],
  templateUrl: './users.html',
  styleUrl: './users.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class UsersComponent implements OnInit {
  private userAdmin = inject(UserAdminService);

  users = this.userAdmin.users$;
  loading = this.userAdmin.loading$;
  error = this.userAdmin.error$;

  inviteOpen = signal(false);
  inviteEmail = signal('');
  inviteName = signal('');
  inviteError = signal('');
  inviting = signal(false);

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.userAdmin.load().subscribe();
  }

  sendInvite(): void {
    if (!this.inviteEmail().includes('@') || !this.inviteName().trim()) {
      this.inviteError.set('Enter a name and a valid email address.');
      return;
    }
    this.inviteError.set('');
    this.inviting.set(true);
    this.userAdmin.invite(this.inviteEmail(), this.inviteName()).subscribe((result) => {
      this.inviting.set(false);
      if (result.ok) {
        this.inviteEmail.set('');
        this.inviteName.set('');
        this.inviteOpen.set(false);
      } else {
        this.inviteError.set(result.message);
      }
    });
  }

  removeUser(id: string): void {
    this.userAdmin.deactivate(id).subscribe();
  }
}
