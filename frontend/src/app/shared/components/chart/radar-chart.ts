import { ChangeDetectionStrategy, Component, Input } from '@angular/core';

export interface RadarSeries {
  name: string;
  color: string;
  values: number[];
}

@Component({
  selector: 'dt-radar-chart',
  standalone: true,
  template: `
    <svg [attr.viewBox]="'0 0 ' + size + ' ' + size" class="dt-radar">
      @for (ring of rings; track ring) {
        <polygon [attr.points]="ringPoints(ring)" fill="none" stroke="var(--chart-grid)" stroke-width="1" />
      }
      @for (i of axisIndices(); track i) {
        <line [attr.x1]="center" [attr.y1]="center" [attr.x2]="axisPoint(i, 1)[0]" [attr.y2]="axisPoint(i, 1)[1]" stroke="var(--chart-grid)" stroke-width="1" />
        <text [attr.x]="axisPoint(i, 1.18)[0]" [attr.y]="axisPoint(i, 1.18)[1]" class="dt-radar__label" text-anchor="middle">{{ labels[i] }}</text>
      }
      @for (s of series; track s.name) {
        <polygon [attr.points]="seriesPoints(s)" [attr.fill]="s.color" fill-opacity="0.12" [attr.stroke]="s.color" stroke-width="2" />
      }
    </svg>
  `,
  styles: [
    `
      .dt-radar {
        width: 100%;
        height: 100%;
        overflow: visible;
      }
      .dt-radar__label {
        font-size: 9px;
        fill: var(--color-text-muted);
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RadarChartComponent {
  @Input({ required: true }) labels!: string[];
  @Input({ required: true }) series!: RadarSeries[];
  @Input() size = 220;

  rings = [0.25, 0.5, 0.75, 1];

  get center(): number {
    return this.size / 2;
  }

  get radius(): number {
    return this.size / 2 - 28;
  }

  axisIndices(): number[] {
    return this.labels.map((_, i) => i);
  }

  private pointFor(i: number, r: number): [number, number] {
    const angle = (Math.PI * 2 * i) / this.labels.length - Math.PI / 2;
    return [this.center + Math.cos(angle) * this.radius * r, this.center + Math.sin(angle) * this.radius * r];
  }

  axisPoint(i: number, r: number): [number, number] {
    return this.pointFor(i, r);
  }

  ringPoints(r: number): string {
    return this.labels.map((_, i) => this.pointFor(i, r).join(',')).join(' ');
  }

  seriesPoints(s: RadarSeries): string {
    return s.values.map((v, i) => this.pointFor(i, Math.max(0, Math.min(1, v))).join(',')).join(' ');
  }
}
