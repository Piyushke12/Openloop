import { Sidebar } from '@/components';
import Router from './Router';

export default function App() {
  return (
    <div className="flex h-screen bg-[#1a1a1a]">
      <Sidebar />
      <main className="flex-1 min-w-0 overflow-hidden">
        <Router />
      </main>
    </div>
  );
}
