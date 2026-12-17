import { Routes } from '@angular/router';
import { Dashboard } from './pages/dashboard';
import { Upload } from './pages/upload';
import { Schema } from './pages/schema';
import { Rules } from './pages/rules';
import { Run } from './pages/run';
import { Review } from './pages/review';
import { Transform } from './pages/transform';

export const routes: Routes = [
  { path: '', component: Dashboard },
  { path: 'upload', component: Upload },
  { path: 'schema', component: Schema },
  { path: 'rules', component: Rules },
  { path: 'run', component: Run },
  { path: 'review', component: Review },
  { path: 'transform', component: Transform },
  { path: '**', redirectTo: '' },
];
