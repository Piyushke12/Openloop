import { NavLink, Link } from 'react-router-dom';

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <Link to="/settings" className="profile">
        <div className="avatar">PK</div>
        <div className="who">
          <div className="name">Piyush Kesharwani</div>
          <div className="plan">Free plan</div>
        </div>
      </Link>

      <div className="nav-group">
        <NavLink to="/" end className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M3 10L10 4L17 10M5 8.5V16H15V8.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>Home</span>
        </NavLink>
      </div>

      <div className="nav-group">
        <div className="nav-label">Build</div>
        <NavLink to="/loops" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M10 3C14 3 17 6.1 17 10C17 12.8 15.3 15.2 12.9 16.2" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            <path d="M10 17C6 17 3 13.9 3 10C3 7.2 4.7 4.8 7.1 3.8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            <path d="M12.9 13L13.2 16.4L16.5 15.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>Loops</span>
        </NavLink>
        <NavLink to="/chat" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M3 10C3 6.1 6.6 3 11 3C15.4 3 18 6 18 9.5C18 13 15.4 15.5 11 15.5C10.1 15.5 9.3 15.4 8.5 15.1L4.5 17L5.5 13.7C4 12.4 3 11.1 3 10Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
          </svg>
          <span>Chats</span>
        </NavLink>
        <button className="nav-item disabled" title="Coming soon">
          <svg viewBox="0 0 20 20" fill="none">
            <rect x="3" y="3" width="14" height="14" rx="2.5" stroke="currentColor" strokeWidth="1.5" />
            <path d="M7 7H13M7 10H13M7 13H10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
          </svg>
          <span>Plans</span>
        </button>
      </div>

      <div className="nav-group">
        <div className="nav-label">Observe</div>
        <button className="nav-item disabled" title="Coming soon">
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M3 15V9M9 15V5M15 15V11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
          </svg>
          <span>Metrics</span>
        </button>
      </div>

      <div className="nav-group">
        <div className="nav-label">Configure</div>
        <NavLink to="/settings" className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}>
          <svg viewBox="0 0 20 20" fill="none">
            <circle cx="10" cy="10" r="2.4" stroke="currentColor" strokeWidth="1.6" />
            <path d="M10 3.5V5M10 15V16.5M16.5 10H15M5 10H3.5M14.6 5.4L13.5 6.5M6.5 13.5L5.4 14.6M14.6 14.6L13.5 13.5M6.5 6.5L5.4 5.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
          </svg>
          <span>Settings</span>
        </NavLink>
      </div>

      <div className="sidebar-bottom">
        <button className="nav-item logout disabled" title="Coming soon">
          <svg viewBox="0 0 20 20" fill="none">
            <path d="M8 17H4.5C3.7 17 3 16.3 3 15.5V4.5C3 3.7 3.7 3 4.5 3H8M13 14L17 10L13 6M17 10H8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>Log out</span>
        </button>
      </div>
    </aside>
  );
}
