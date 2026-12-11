import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';
import { IconComponent } from '../icon/icon';

@Component({
  selector: 'dt-modal',
  standalone: true,
  imports: [IconComponent],
  template: `
    @if (open) {
      <div class="dt-modal-backdrop" (click)="onBackdropClick()">
        <div class="dt-modal" [style.width.px]="width" (click)="$event.stopPropagation()">
          <div class="dt-modal__header">
            <h2 class="text-section-title">{{ title }}</h2>
            <button type="button" class="dt-modal__close" (click)="close.emit()">
              <dt-icon name="x" [size]="16" />
            </button>
          </div>
          <div class="dt-modal__body">
            <ng-content />
          </div>
        </div>
      </div>
    }
  `,
  styles: [
    `
      .dt-modal-backdrop {
        position: fixed;
        inset: 0;
        background: rgba(17, 24, 39, 0.4);
        display: flex;
        align-items: center;
        justify-content: center;
        z-index: 100;
        padding: var(--space-4);
      }
      .dt-modal {
        background: var(--color-surface);
        border-radius: var(--radius-lg);
        box-shadow: var(--shadow-md);
        max-width: 100%;
        max-height: 88vh;
        display: flex;
        flex-direction: column;
      }
      .dt-modal__header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: var(--space-4) var(--space-5);
        border-bottom: 1px solid var(--color-border);
      }
      .dt-modal__close {
        background: none;
        border: none;
        color: var(--color-text-muted);
        cursor: pointer;
        padding: var(--space-1);
        border-radius: var(--radius-sm);
      }
      .dt-modal__close:hover {
        background: var(--color-surface-sunken);
        color: var(--color-text-primary);
      }
      .dt-modal__body {
        padding: var(--space-5);
        overflow-y: auto;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModalComponent {
  @Input() open = false;
  @Input() title = '';
  @Input() width = 520;
  @Input() closeOnBackdrop = true;
  @Output() close = new EventEmitter<void>();

  onBackdropClick(): void {
    if (this.closeOnBackdrop) {
      this.close.emit();
    }
  }
}
