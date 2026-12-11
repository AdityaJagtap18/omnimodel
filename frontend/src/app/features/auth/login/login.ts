import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { IconComponent } from '../../../shared/components/icon/icon';
import { ButtonComponent } from '../../../shared/components/button/button';
import { AuthService } from '../../../core/services/auth.service';

@Component({
  selector: 'dt-login',
  standalone: true,
  imports: [ReactiveFormsModule, IconComponent, ButtonComponent],
  templateUrl: './login.html',
  styleUrl: './login.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LoginComponent {
  private fb = inject(FormBuilder);
  private auth = inject(AuthService);
  private router = inject(Router);

  showPassword = signal(false);
  submitting = signal(false);
  errorMessage = signal('');

  form = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(6)]],
    remember: [true],
  });

  togglePassword(): void {
    this.showPassword.update((v) => !v);
  }

  submit(): void {
    this.errorMessage.set('');
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const { email, password } = this.form.getRawValue();
    this.doLogin(email, password);
  }

  /** Signs in with a seeded demo admin account, for trying the app without registering first. */
  demoLogin(): void {
    this.errorMessage.set('');
    this.doLogin('demo@docutune-test.com', 'demo-password-1');
  }

  private doLogin(email: string, password: string): void {
    this.submitting.set(true);
    this.auth.login(email, password).subscribe((result) => {
      this.submitting.set(false);
      if (result.ok) {
        const role = this.auth.role();
        this.router.navigate([role === 'admin' ? '/admin/overview' : '/app/chat']);
      } else {
        this.errorMessage.set(result.message);
      }
    });
  }
}
