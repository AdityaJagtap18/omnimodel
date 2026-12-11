import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { ButtonComponent } from '../../../shared/components/button/button';
import { IconComponent } from '../../../shared/components/icon/icon';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { PlatformSettingsService } from '../../../core/services/platform-settings.service';

@Component({
  selector: 'dt-settings',
  standalone: true,
  imports: [PageHeaderComponent, ButtonComponent, IconComponent, LoadingComponent, ErrorBannerComponent],
  templateUrl: './settings.html',
  styleUrl: './settings.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SettingsComponent implements OnInit {
  private settingsService = inject(PlatformSettingsService);

  remote = this.settingsService.settings$;
  loading = this.settingsService.loading$;
  error = this.settingsService.error$;

  platformName = signal('');
  gpuAcceleration = signal(true);
  mlflowTrackingUrl = signal('');
  saving = signal(false);
  saved = signal(false);
  saveError = signal('');

  ngOnInit(): void {
    this.loadSettings();
  }

  loadSettings(): void {
    this.settingsService.load().subscribe(() => {
      const current = this.remote();
      if (current) {
        this.platformName.set(current.platformName);
        this.mlflowTrackingUrl.set(current.mlflowTrackingUrl);
        this.gpuAcceleration.set(current.gpuAccelerationEnabled);
      }
    });
  }

  save(): void {
    this.saveError.set('');
    this.saving.set(true);
    this.settingsService
      .save({
        platformName: this.platformName(),
        mlflowTrackingUrl: this.mlflowTrackingUrl(),
        gpuAccelerationEnabled: this.gpuAcceleration(),
      })
      .subscribe((result) => {
        this.saving.set(false);
        if (result.ok) {
          this.saved.set(true);
          setTimeout(() => this.saved.set(false), 1800);
        } else {
          this.saveError.set(result.message);
        }
      });
  }
}
