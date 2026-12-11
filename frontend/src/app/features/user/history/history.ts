import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { Router } from '@angular/router';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { IconComponent } from '../../../shared/components/icon/icon';
import { EmptyStateComponent } from '../../../shared/components/empty-state/empty-state';
import { ChatService } from '../../../core/services/chat.service';

@Component({
  selector: 'dt-history',
  standalone: true,
  imports: [PageHeaderComponent, IconComponent, EmptyStateComponent],
  templateUrl: './history.html',
  styleUrl: './history.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class HistoryComponent {
  private chat = inject(ChatService);
  private router = inject(Router);

  conversations = this.chat.conversations$;

  open(id: string): void {
    this.chat.selectConversation(id);
    this.router.navigate(['/app/chat']);
  }
}
