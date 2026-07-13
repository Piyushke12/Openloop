import { Link } from 'react-router-dom';

export default function Topbar() {
  return (
    <header className="topbar">
      <Link to="/" className="brand">
        <div className="brand-mark">
          <svg width="17" height="17" viewBox="0 0 32 32" fill="none">
            <path d="M16 5C22 5 27 9.5 27 16C27 20.5 24 24 20 25.3" stroke="#4CC9C0" strokeWidth="2.6" strokeLinecap="round" />
            <path d="M16 27C10 27 5 22.5 5 16C5 11.5 8 8 12 6.7" stroke="#C792EA" strokeWidth="2.6" strokeLinecap="round" />
            <path d="M20 21L20.5 25.7L24.8 24.5" stroke="#4CC9C0" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M12 11L11.5 6.3L7.2 7.5" stroke="#C792EA" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
        <div className="brand-name">OpenLoop</div>
      </Link>

      <div className="top-actions">
        <Link to="/settings">
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M3 15V9M9 15V5M15 15V11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          Metrics
        </Link>
        <div className="divider" />
        <Link to="/settings">
          <svg viewBox="0 0 20 20" fill="none">
            <circle cx="10" cy="10" r="2.4" stroke="currentColor" strokeWidth="1.6" />
            <path d="M10 3.5V5M10 15V16.5M16.5 10H15M5 10H3.5M14.6 5.4L13.5 6.5M6.5 13.5L5.4 14.6M14.6 14.6L13.5 13.5M6.5 6.5L5.4 5.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
          </svg>
          Settings
        </Link>
      </div>
    </header>
  );
}
