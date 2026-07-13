import { useEffect, useState } from 'react';

export default function SettingsPage() {
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem('ol-reduced-motion');
    if (stored === 'true') {
      setReducedMotion(true);
      document.documentElement.classList.add('reduce-motion');
    }
  }, []);

  const toggle = () => {
    const next = !reducedMotion;
    setReducedMotion(next);
    window.localStorage.setItem('ol-reduced-motion', String(next));
    document.documentElement.classList.toggle('reduce-motion', next);
  };

  return (
    <div style={{ maxWidth: '720px', paddingTop: '4px' }}>
      <div className="page-header" style={{ marginBottom: '26px' }}>
        <div className="page-title-row">
          <div className="page-icon" style={{ background: 'var(--chat-soft)', borderColor: 'rgba(199,146,234,.28)', color: 'var(--chat)' }}>
            <svg width="18" height="18" viewBox="0 0 20 20" fill="none">
              <circle cx="10" cy="10" r="2.4" stroke="currentColor" strokeWidth="1.6" />
              <path d="M10 3.5V5M10 15V16.5M16.5 10H15M5 10H3.5M14.6 5.4L13.5 6.5M6.5 13.5L5.4 14.6M14.6 14.6L13.5 13.5M6.5 6.5L5.4 5.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
            </svg>
          </div>
          <div className="page-title">
            <h1>Settings</h1>
            <p>Preferences for the OpenLoop dashboard.</p>
          </div>
        </div>
      </div>

      <div className="ol-card" style={{ maxWidth: '560px' }}>
        <div className="ol-card-header">
          <span className="ol-label" style={{ margin: 0 }}>Accessibility</span>
        </div>
        <div className="ol-card-body">
          <label style={{ display: 'flex', alignItems: 'center', gap: '12px', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={reducedMotion}
              onChange={toggle}
              style={{ width: '18px', height: '18px', accentColor: 'var(--loop)' }}
            />
            <span style={{ fontSize: '14px', color: 'var(--text-dim)' }}>
              Reduce motion (disable pulsing and hover transforms)
            </span>
          </label>
        </div>
      </div>
    </div>
  );
}
