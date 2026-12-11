import { ChangeDetectionStrategy, Component, Input, OnChanges } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { Observable, map, shareReplay } from 'rxjs';
import { AsyncPipe } from '@angular/common';

const RAW_CACHE = new Map<string, Observable<string>>();

@Component({
  selector: 'dt-icon',
  standalone: true,
  imports: [AsyncPipe],
  template: `<span class="dt-icon" [style.width.px]="size" [style.height.px]="size" [innerHTML]="svg$ | async"></span>`,
  styles: [
    `
      .dt-icon {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
        color: inherit;
      }
      .dt-icon ::ng-deep svg {
        width: 100%;
        height: 100%;
        display: block;
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class IconComponent implements OnChanges {
  @Input({ required: true }) name!: string;
  @Input() size = 16;

  svg$!: Observable<SafeHtml>;

  constructor(private http: HttpClient, private sanitizer: DomSanitizer) {}

  ngOnChanges(): void {
    const key = this.name;
    if (!RAW_CACHE.has(key)) {
      RAW_CACHE.set(key, this.http.get(`/assets/icons/${key}.svg`, { responseType: 'text' }).pipe(shareReplay(1)));
    }
    this.svg$ = RAW_CACHE.get(key)!.pipe(map((raw) => this.sanitizer.bypassSecurityTrustHtml(raw)));
  }
}
