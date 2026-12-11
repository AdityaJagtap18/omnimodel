import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

export interface StepperStep {
  label: string;
}

@Component({
  selector: 'dt-stepper',
  standalone: true,
  template: `
    <div class="dt-stepper">
      @for (step of steps; track step.label; let i = $index; let last = $last) {
        <div class="dt-stepper__step">
          <div class="dt-stepper__marker" [class.dt-stepper__marker--active]="i === activeIndex" [class.dt-stepper__marker--done]="i < activeIndex">
            @if (i < activeIndex) {
              <span>&#10003;</span>
            } @else {
              <span>{{ i + 1 }}</span>
            }
          </div>
          <span class="dt-stepper__label" [class.dt-stepper__label--active]="i === activeIndex">{{ step.label }}</span>
        </div>
        @if (!last) {
          <div class="dt-stepper__connector" [class.dt-stepper__connector--done]="i < activeIndex"></div>
        }
      }
    </div>
  `,
  styles: [
    `
      .dt-stepper {
        display: flex;
        align-items: center;
      }
      .dt-stepper__step {
        display: flex;
        align-items: center;
        gap: var(--space-2);
      }
      .dt-stepper__marker {
        width: 24px;
        height: 24px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: var(--font-size-sm);
        font-weight: var(--font-weight-semibold);
        background: var(--color-surface-sunken);
        color: var(--color-text-muted);
        border: 1px solid var(--color-border-strong);
        flex-shrink: 0;
      }
      .dt-stepper__marker--active {
        background: var(--color-accent-500);
        color: var(--color-accent-contrast);
        border-color: var(--color-accent-500);
      }
      .dt-stepper__marker--done {
        background: var(--color-accent-50);
        color: var(--color-accent-600);
        border-color: var(--color-accent-300);
      }
      .dt-stepper__label {
        font-size: var(--font-size-sm);
        color: var(--color-text-muted);
        white-space: nowrap;
      }
      .dt-stepper__label--active {
        color: var(--color-text-primary);
        font-weight: var(--font-weight-medium);
      }
      .dt-stepper__connector {
        width: 40px;
        height: 1px;
        background: var(--color-border-strong);
        margin: 0 var(--space-2);
      }
      .dt-stepper__connector--done {
        background: var(--color-accent-500);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StepperComponent {
  @Input({ required: true }) steps!: StepperStep[];
  @Input() activeIndex = 0;
}
