import { Sidebar, Topbar } from '@/components';
import Router from './Router';

export default function App() {
  return (
    <div className="shell">
      <Topbar />
      <div className="body">
        <Sidebar />
        <main className="content">
          <Router />
        </main>
      </div>
    </div>
  );
}
