import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

@Component({
  selector: 'dt-loading',
  standalone: true,
  template: `
    <div class="dt-loading">
      <span class="dt-loading__dot"></span>
      <span class="dt-loading__dot"></span>
      <span class="dt-loading__dot"></span>
      @if (label) {
        <span class="text-helper dt-loading__label">{{ label }}</span>
      }
    </div>
  `,
  styles: [
    `
      .dt-loading {
        display: inline-flex;
        align-items: center;
        gap: 4px;
      }
      .dt-loading__dot {
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background: var(--color-text-muted);
        animation: dt-bounce 1s infinite ease-in-out;
      }
      .dt-loading__dot:nth-child(2) {
        animation-delay: 0.15s;
      }
      .dt-loading__dot:nth-child(3) {
        animation-delay: 0.3s;
      }
      .dt-loading__label {
        margin-left: var(--space-2);
      }
      @keyframes dt-bounce {
        0%,
        80%,
        100% {
          opacity: 0.3;
          transform: translateY(0);
        }
        40% {
          opacity: 1;
          transform: translateY(-3px);
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LoadingComponent {
  @Input() label = '';
}
