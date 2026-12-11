import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { PageHeaderComponent } from '../../../shared/components/page-header/page-header';
import { IconComponent } from '../../../shared/components/icon/icon';
import { ButtonComponent } from '../../../shared/components/button/button';
import { ModelSelectorComponent } from '../../../shared/components/model-selector/model-selector';
import { LoadingComponent } from '../../../shared/components/loading/loading';
import { ErrorBannerComponent } from '../../../shared/components/error-banner/error-banner';
import { CompareService } from '../../../core/services/compare.service';
import { ModelRegistryService } from '../../../core/services/model-registry.service';
import { CompareResult } from '../../../core/models/chat.model';

@Component({
  selector: 'dt-compare',
  standalone: true,
  imports: [FormsModule, PageHeaderComponent, IconComponent, ButtonComponent, ModelSelectorComponent, LoadingComponent, ErrorBannerComponent],
  templateUrl: './compare.html',
  styleUrl: './compare.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompareComponent {
  private compareService = inject(CompareService);
  private models = inject(ModelRegistryService);

  baseModelOptions = this.models.getBaseModels().map((m) => ({ id: m.id, label: `${m.name} (Untrained)`, kind: 'base' as const }));
  trainedModelOptions = this.models.getTrainedModels().map((m) => ({ id: m.id, label: `${m.name} (${m.method})`, kind: 'trained' as const }));

  baseModelId = signal(this.baseModelOptions[0]?.id ?? '');
  trainedModelId = signal(this.trainedModelOptions[0]?.id ?? '');

  prompt = signal('Extract the key information from this invoice in JSON.');

  running = signal(false);
  result = signal<{ base: CompareResult; trained: CompareResult } | null>(null);
  error = signal('');

  run(): void {
    this.running.set(true);
    this.result.set(null);
    this.error.set('');
    this.compareService.run(this.prompt(), this.baseModelId(), this.trainedModelId()).subscribe((res) => {
      this.running.set(false);
      if (res.ok) {
        this.result.set(res.result);
      } else {
        this.error.set(res.message);
      }
    });
  }

  clear(): void {
    this.result.set(null);
    this.error.set('');
  }

  copy(text: string): void {
    navigator.clipboard?.writeText(text);
  }
}
