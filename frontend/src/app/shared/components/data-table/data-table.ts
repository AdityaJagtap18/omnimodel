import { ChangeDetectionStrategy, Component } from '@angular/core';

/** Shared chrome for tabular content; thead/tbody markup is provided by the consuming feature via content projection. */
@Component({
  selector: 'dt-table',
  standalone: true,
  template: `
    <div class="dt-table-wrap">
      <table class="dt-table">
        <ng-content />
      </table>
    </div>
  `,
  styles: [
    `
      .dt-table-wrap {
        overflow-x: auto;
        border-radius: var(--radius-lg);
      }
      .dt-table {
        width: 100%;
        border-collapse: collapse;
        font-size: var(--font-size-base);
      }
      .dt-table ::ng-deep thead th {
        text-align: left;
        padding: var(--space-3) var(--space-4);
        font-size: var(--font-size-sm);
        font-weight: var(--font-weight-semibold);
        color: var(--color-text-secondary);
        border-bottom: 1px solid var(--color-border);
        white-space: nowrap;
        background: var(--color-surface-muted);
      }
      .dt-table ::ng-deep thead th.sortable {
        cursor: pointer;
        user-select: none;
      }
      .dt-table ::ng-deep tbody td {
        padding: var(--space-3) var(--space-4);
        border-bottom: 1px solid var(--color-border);
        color: var(--color-text-primary);
        vertical-align: middle;
      }
      .dt-table ::ng-deep tbody tr:last-child td {
        border-bottom: none;
      }
      .dt-table ::ng-deep tbody tr:hover {
        background: var(--color-surface-muted);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DataTableComponent {}
