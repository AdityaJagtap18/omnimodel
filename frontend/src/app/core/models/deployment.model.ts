export type DeploymentHealth = 'healthy' | 'degraded' | 'down';

export interface Deployment {
  id: string;
  modelName: string;
  version: string;
  environment: 'production' | 'staging';
  health: DeploymentHealth;
  deployedAt: string;
  endpoint: string;
  requestsPerMin: number;
  avgLatencyMs: number;
}

export interface OverviewStats {
  registeredModels: number;
  datasets: number;
  totalExperiments: number;
  experimentsTrend: number;
  trainingJobsRunning: number;
  deployedModels: number;
  recentActivity: { time: string; message: string; icon: string }[];
}
