import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';
import { IconComponent } from '../icon/icon';
import { ModelOption } from '../../../core/models/model.model';

@Component({
  selector: 'dt-model-selector',
  standalone: true,
  imports: [IconComponent],
  template: `
    <div class="model-selector">
      @if (label) {
        <label class="text-label">{{ label }}</label>
      }
      <div class="model-selector__control" (click)="open = !open" (keydown.enter)="open = !open" tabindex="0">
        <dt-icon name="model" [size]="14" />
        <span class="model-selector__value">{{ selectedLabel() }}</span>
        <dt-icon name="chevron-down" [size]="14" />
      </div>
      @if (open) {
        <div class="model-selector__menu">
          @for (opt of options; track opt.id) {
            <button type="button" class="model-selector__item" (click)="select(opt)">
              <span>{{ opt.label }}</span>
              @if (opt.sublabel) {
                <span class="text-helper">{{ opt.sublabel }}</span>
              }
            </button>
          }
        </div>
      }
    </div>
  `,
  styles: [
    `
      .model-selector {
        position: relative;
        display: flex;
        flex-direction: column;
        gap: 6px;
      }
      .model-selector__control {
        display: flex;
        align-items: center;
        gap: var(--space-2);
        padding: 7px 10px;
        border: 1px solid var(--color-border-strong);
        border-radius: var(--radius-md);
        background: var(--color-surface);
        cursor: pointer;
        font-size: var(--font-size-base);
        color: var(--color-text-primary);
        min-width: 180px;
      }
      .model-selector__control:hover {
        border-color: var(--color-accent-500);
      }
      .model-selector__value {
        flex: 1;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .model-selector__menu {
        position: absolute;
        top: calc(100% + 4px);
        left: 0;
        right: 0;
        background: var(--color-surface);
        border: 1px solid var(--color-border);
        border-radius: var(--radius-md);
        box-shadow: var(--shadow-md);
        z-index: 20;
        max-height: 260px;
        overflow-y: auto;
      }
      .model-selector__item {
        width: 100%;
        display: flex;
        flex-direction: column;
        align-items: flex-start;
        gap: 1px;
        padding: var(--space-2) var(--space-3);
        background: none;
        border: none;
        cursor: pointer;
        text-align: left;
        font-size: var(--font-size-base);
        color: var(--color-text-primary);
      }
      .model-selector__item:hover {
        background: var(--color-surface-sunken);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModelSelectorComponent {
  @Input({ required: true }) options!: ModelOption[];
  @Input() value = '';
  @Input() label = '';
  @Output() valueChange = new EventEmitter<string>();

  open = false;

  selectedLabel(): string {
    return this.options.find((o) => o.id === this.value)?.label ?? 'Select model';
  }

  select(opt: ModelOption): void {
    this.value = opt.id;
    this.valueChange.emit(opt.id);
    this.open = false;
  }
}
