import { NavLink, useNavigate } from 'react-router-dom';
import { useState } from 'react';

export default function Sidebar() {
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');

  const handleNewChat = () => {
    navigate('/chat');
    window.location.reload();
  };

  return (
    <aside style={{ width: '260px', backgroundColor: '#1a1a1a', borderRight: '1px solid #2a2a2a' }} className="flex flex-col h-full">
      {/* Logo */}
      <div style={{ padding: '20px 16px', marginBottom: '8px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{ width: '28px', height: '28px', borderRadius: '50%', backgroundColor: '#1a1a1a', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <svg viewBox="0 0 174.825 174.825" style={{ width: '20px', height: '20px' }} fill="white">
              <path d="M89.383,68.914c-0.685,1.756-3.623,1.863-4.122,0c-0.49-1.867-6.254-20.734-6.254-20.734l-3.602,23.401
                c0,0-0.07,10.376-5.824,10.412c-4.984,1.297-19.205,2.214-23.407,0c-3.051-1.607-19.263-7.885-19.229-20.052
                C26.97,49.252,29.29,24.192,75.019,0C-19.777,18.2-26.56,150.305,70.903,173.432c-30.229-19.103-39.053-40.658-41.196-49.542
                c-2.825-11.618,1.833-26.927,15.095-26.927c12.666,0,42.475,5.262,42.475,61.343c0-56.105,30.573-61.343,41.303-61.343
                c12.477,0,19.388,15.418,15.119,29.68c-4.274,14.26-19.918,37.983-41.211,48.183c100.021-22.365,90.612-158.534,0-174.819
                c2.046,1.379,51.977,24.88,46.703,61.942c-1.777,10.912-7.702,18.237-13.73,20.051c-6.028,1.815-27.779,1.678-30.416,0
                c-2.624-1.674-5.163-6.752-5.492-10.412c-0.329-3.653-3.593-23.4-3.593-23.4S90.063,67.148,89.383,68.914z"/>
            </svg>
          </div>
          <span style={{ fontSize: '15px', fontWeight: 500, color: '#e5e5e5' }}>Open Wing</span>
        </div>
      </div>

      {/* New Chat Button */}
      <div style={{ padding: '0 12px', marginBottom: '16px' }}>
        <button
          onClick={handleNewChat}
          style={{
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            padding: '10px 12px',
            borderRadius: '8px',
            backgroundColor: '#2a2a2a',
            color: '#e5e5e5',
            fontSize: '14px',
            fontWeight: 500,
            border: 'none',
            cursor: 'pointer'
          }}
        >
          <svg style={{ width: '16px', height: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="12" y1="5" x2="12" y2="19"></line>
            <line x1="5" y1="12" x2="19" y2="12"></line>
          </svg>
          New chat
        </button>
      </div>

      {/* Search */}
      <div style={{ padding: '0 12px', marginBottom: '24px' }}>
        <div style={{ position: 'relative' }}>
          <svg style={{ position: 'absolute', left: '12px', top: '50%', transform: 'translateY(-50%)', width: '16px', height: '16px', color: '#666' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8"></circle>
            <line x1="21" y1="21" x2="16.65" y2="16.65"></line>
          </svg>
          <input
            type="text"
            placeholder="Search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{
              width: '100%',
              paddingLeft: '36px',
              paddingRight: '12px',
              paddingTop: '8px',
              paddingBottom: '8px',
              backgroundColor: '#2a2a2a',
              color: '#e5e5e5',
              fontSize: '14px',
              borderRadius: '8px',
              border: 'none',
              outline: 'none'
            }}
          />
        </div>
      </div>

      {/* Navigation */}
      <nav style={{ flex: 1, padding: '0 8px', overflowY: 'auto' }}>
        {/* Customize Section */}
        <div style={{ marginBottom: '24px' }}>
          <p style={{ padding: '0 12px', fontSize: '11px', fontWeight: 600, color: '#666', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '8px' }}>Customize</p>
          <button style={{ width: '100%', display: 'flex', alignItems: 'center', gap: '10px', padding: '8px 12px', color: '#999', fontSize: '14px', borderRadius: '8px', border: 'none', background: 'transparent', cursor: 'pointer' }}>
            <svg style={{ width: '16px', height: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3"></circle>
              <path d="M12 1v6m0 6v6m4.22-10.22l4.24-4.24M6.34 6.34L2.1 2.1m17.8 17.8l-4.24-4.24M6.34 17.66l-4.24 4.24M23 12h-6m-6 0H1m20.24-4.24l-4.24 4.24M6.34 6.34l-4.24-4.24"></path>
            </svg>
            Customize
          </button>
        </div>

        {/* Library Section */}
        <div style={{ marginBottom: '24px' }}>
          <p style={{ padding: '0 12px', fontSize: '11px', fontWeight: 600, color: '#666', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '8px' }}>Library</p>
          <ul style={{ listStyle: 'none', display: 'flex', flexDirection: 'column', gap: '2px' }}>
            <li>
              <NavLink
                to="/chat"
                style={({ isActive }) => ({
                  display: 'flex',
                  alignItems: 'center',
                  gap: '10px',
                  padding: '8px 12px',
                  fontSize: '14px',
                  borderRadius: '8px',
                  textDecoration: 'none',
                  backgroundColor: isActive ? '#2a2a2a' : 'transparent',
                  color: isActive ? '#e5e5e5' : '#999'
                })}
              >
                <svg style={{ width: '16px', height: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                </svg>
                Chats
              </NavLink>
            </li>
            <li>
              <NavLink
                to="/knowledge-base"
                style={({ isActive }) => ({
                  display: 'flex',
                  alignItems: 'center',
                  gap: '10px',
                  padding: '8px 12px',
                  fontSize: '14px',
                  borderRadius: '8px',
                  textDecoration: 'none',
                  backgroundColor: isActive ? '#2a2a2a' : 'transparent',
                  color: isActive ? '#e5e5e5' : '#999'
                })}
              >
                <svg style={{ width: '16px', height: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>
                  <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>
                </svg>
                Knowledge Base
              </NavLink>
            </li>
            <li>
              <NavLink
                to="/repositories"
                style={({ isActive }) => ({
                  display: 'flex',
                  alignItems: 'center',
                  gap: '10px',
                  padding: '8px 12px',
                  fontSize: '14px',
                  borderRadius: '8px',
                  textDecoration: 'none',
                  backgroundColor: isActive ? '#2a2a2a' : 'transparent',
                  color: isActive ? '#e5e5e5' : '#999'
                })}
              >
                <svg style={{ width: '16px', height: '16px' }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>
                </svg>
                Talk to your Repository
              </NavLink>
            </li>
          </ul>
        </div>
      </nav>

      {/* Bottom Section - User Profile */}
      <div style={{ padding: '12px', marginTop: 'auto', borderTop: '1px solid #2a2a2a' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '8px', borderRadius: '8px', cursor: 'pointer' }}>
          <div style={{ width: '32px', height: '32px', borderRadius: '50%', background: 'linear-gradient(to bottom right, #d97757, #e8b4a2)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'white', fontSize: '14px', fontWeight: 500 }}>
            P
          </div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <p style={{ fontSize: '14px', color: '#e5e5e5', fontWeight: 500, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>Piyush</p>
            <p style={{ fontSize: '12px', color: '#666', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>Free plan</p>
          </div>
        </div>
      </div>
    </aside>
  );
}
