import { useEffect, useCallback } from 'react';

export interface DialogProps {
  isOpen: boolean;
  onClose: () => void;
  title?: string;
  description?: string;
  children?: React.ReactNode;
  footer?: React.ReactNode;
  size?: 'sm' | 'md' | 'lg';
  closeOnOverlayClick?: boolean;
  closeOnEscape?: boolean;
}

export interface ConfirmDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title?: string;
  description?: string;
  confirmText?: string;
  cancelText?: string;
  confirmVariant?: 'danger' | 'primary' | 'secondary';
}

const sizeStyles = {
  sm: { maxWidth: '320px' },
  md: { maxWidth: '420px' },
  lg: { maxWidth: '560px' },
};

export function Dialog({
  isOpen,
  onClose,
  title,
  description,
  children,
  footer,
  size = 'md',
  closeOnOverlayClick = true,
  closeOnEscape = true,
}: DialogProps) {
  const handleEscape = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === 'Escape' && closeOnEscape) {
        onClose();
      }
    },
    [onClose, closeOnEscape]
  );

  useEffect(() => {
    if (isOpen) {
      document.addEventListener('keydown', handleEscape);
      document.body.style.overflow = 'hidden';
    }
    return () => {
      document.removeEventListener('keydown', handleEscape);
      document.body.style.overflow = 'unset';
    };
  }, [isOpen, handleEscape]);

  if (!isOpen) return null;

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 1000,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {/* Backdrop */}
      <div
        onClick={closeOnOverlayClick ? onClose : undefined}
        style={{
          position: 'absolute',
          inset: 0,
          backgroundColor: 'rgba(0, 0, 0, 0.6)',
          backdropFilter: 'blur(4px)',
        }}
      />

      {/* Dialog Content */}
      <div
        style={{
          position: 'relative',
          width: '100%',
          maxWidth: sizeStyles[size].maxWidth,
          margin: '16px',
          backgroundColor: '#1a1a1a',
          borderRadius: '12px',
          border: '1px solid #2a2a2a',
          boxShadow: '0 20px 40px rgba(0, 0, 0, 0.4)',
          animation: 'dialogEnter 0.2s ease-out',
        }}
      >
        {/* Header */}
        {(title || description) && (
          <div style={{ padding: '20px 20px 0' }}>
            {title && (
              <h2
                style={{
                  fontSize: '16px',
                  fontWeight: 600,
                  color: '#e5e5e5',
                  margin: 0,
                }}
              >
                {title}
              </h2>
            )}
            {description && (
              <p
                style={{
                  fontSize: '14px',
                  color: '#999',
                  margin: '8px 0 0',
                  lineHeight: 1.5,
                }}
              >
                {description}
              </p>
            )}
          </div>
        )}

        {/* Body */}
        {children && (
          <div style={{ padding: description ? '16px 20px' : '20px' }}>{children}</div>
        )}

        {/* Footer */}
        {footer && (
          <div
            style={{
              padding: '12px 20px 16px',
              display: 'flex',
              justifyContent: 'flex-end',
              gap: '8px',
              borderTop: '1px solid #2a2a2a',
            }}
          >
            {footer}
          </div>
        )}

        {/* Animation */}
        <style>{`
          @keyframes dialogEnter {
            from {
              opacity: 0;
              transform: scale(0.95);
            }
            to {
              opacity: 1;
              transform: scale(1);
            }
          }
        `}</style>
      </div>
    </div>
  );
}

// Pre-built Confirm Dialog
export function ConfirmDialog({
  isOpen,
  onClose,
  onConfirm,
  title = 'Are you sure?',
  description = 'This action cannot be undone.',
  confirmText = 'Confirm',
  cancelText = 'Cancel',
  confirmVariant = 'primary',
}: ConfirmDialogProps) {
  const confirmColors = {
    danger: { bg: '#dc4446', hover: '#e85d5f' },
    primary: { bg: '#d97757', hover: '#e08a6d' },
    secondary: { bg: '#3a3a3a', hover: '#4a4a4a' },
  };

  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      title={title}
      description={description}
      size="sm"
      footer={
        <>
          <button
            onClick={onClose}
            style={{
              padding: '8px 16px',
              fontSize: '13px',
              color: '#999',
              backgroundColor: 'transparent',
              border: 'none',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s',
            }}
            onMouseEnter={(e) => (e.currentTarget.style.color = '#e5e5e5')}
            onMouseLeave={(e) => (e.currentTarget.style.color = '#999')}
          >
            {cancelText}
          </button>
          <button
            onClick={onConfirm}
            style={{
              padding: '8px 16px',
              fontSize: '13px',
              color: 'white',
              backgroundColor: confirmColors[confirmVariant].bg,
              border: 'none',
              borderRadius: '6px',
              cursor: 'pointer',
              transition: 'all 0.2s',
            }}
            onMouseEnter={(e) =>
              (e.currentTarget.style.backgroundColor = confirmColors[confirmVariant].hover)
            }
            onMouseLeave={(e) =>
              (e.currentTarget.style.backgroundColor = confirmColors[confirmVariant].bg)
            }
          >
            {confirmText}
          </button>
        </>
      }
    />
  );
}

export default Dialog;
