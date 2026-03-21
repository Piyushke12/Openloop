import { useState, useEffect, useRef } from 'react';
import { useKnowledge } from '@/hooks';

export default function KnowledgeBasePage() {
  const [content, setContent] = useState('');
  const [source, setSource] = useState('');
  const [activeTab, setActiveTab] = useState<'text' | 'pdf'>('text');
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const { dataset, isLoading, error, success, initialize, ingestDocument, ingestPdf, clearMessages } = useKnowledge();

  // Initialize dataset on mount
  useEffect(() => {
    initialize();
  }, [initialize]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearMessages();

    if (activeTab === 'text') {
      if (!content.trim() || !dataset) return;

      const result = await ingestDocument({
        content: content.trim(),
        source: source.trim() || undefined,
      });

      if (result) {
        setContent('');
        setSource('');
      }
    } else {
      // PDF upload
      if (!uploadedFile || !dataset) return;

      const result = await ingestPdf(uploadedFile, setUploadProgress);

      if (result) {
        setUploadedFile(null);
        setUploadProgress(0);
        if (fileInputRef.current) {
          fileInputRef.current.value = '';
        }
      }
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file && file.type === 'application/pdf') {
      setUploadedFile(file);
      setSource(file.name);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    if (file && file.type === 'application/pdf') {
      setUploadedFile(file);
      setSource(file.name);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
  };

  return (
    <div style={{ height: '100%', display: 'flex', flexDirection: 'column', backgroundColor: '#1a1a1a' }}>
      {/* Header */}
      <div style={{ padding: '20px 24px', borderBottom: '1px solid #2a2a2a' }}>
        <h1 style={{ fontSize: '20px', fontWeight: 600, color: '#e5e5e5' }}>Knowledge Base</h1>
        <p style={{ fontSize: '14px', color: '#666', marginTop: '4px' }}>Add documents to your knowledge base</p>
      </div>

      {/* Centered Form */}
      <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '32px' }}>
        <div style={{ width: '100%', maxWidth: '600px' }}>
          {/* Tabs */}
          <div style={{ display: 'flex', gap: '8px', marginBottom: '24px' }}>
            <button
              type="button"
              onClick={() => setActiveTab('text')}
              style={{
                flex: 1,
                padding: '12px',
                backgroundColor: activeTab === 'text' ? '#2a2a2a' : 'transparent',
                color: activeTab === 'text' ? '#e5e5e5' : '#666',
                border: '1px solid #333',
                borderRadius: '10px',
                fontSize: '14px',
                fontWeight: 500,
                cursor: 'pointer'
              }}
            >
              Text Input
            </button>
            <button
              type="button"
              onClick={() => setActiveTab('pdf')}
              style={{
                flex: 1,
                padding: '12px',
                backgroundColor: activeTab === 'pdf' ? '#2a2a2a' : 'transparent',
                color: activeTab === 'pdf' ? '#e5e5e5' : '#666',
                border: '1px solid #333',
                borderRadius: '10px',
                fontSize: '14px',
                fontWeight: 500,
                cursor: 'pointer'
              }}
            >
              Upload PDF
            </button>
          </div>

          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {activeTab === 'text' ? (
              <>
                {/* Source Input */}
                <div>
                  <label style={{ display: 'block', fontSize: '14px', fontWeight: 500, color: '#e5e5e5', marginBottom: '8px' }}>
                    Source <span style={{ color: '#666', fontWeight: 400 }}>(optional)</span>
                  </label>
                  <input
                    type="text"
                    value={source}
                    onChange={(e) => setSource(e.target.value)}
                    placeholder="e.g., documentation.pdf"
                    style={{
                      width: '100%',
                      padding: '12px 16px',
                      backgroundColor: '#2a2a2a',
                      border: '1px solid #333',
                      borderRadius: '10px',
                      fontSize: '14px',
                      color: '#e5e5e5',
                      outline: 'none'
                    }}
                    onFocus={(e) => e.target.style.borderColor = '#555'}
                    onBlur={(e) => e.target.style.borderColor = '#333'}
                  />
                </div>

                {/* Content Textarea */}
                <div>
                  <label style={{ display: 'block', fontSize: '14px', fontWeight: 500, color: '#e5e5e5', marginBottom: '8px' }}>
                    Content <span style={{ color: '#d97757' }}>*</span>
                  </label>
                  <textarea
                    value={content}
                    onChange={(e) => setContent(e.target.value)}
                    placeholder="Enter your knowledge content here..."
                    rows={10}
                    style={{
                      width: '100%',
                      padding: '12px 16px',
                      backgroundColor: '#2a2a2a',
                      border: '1px solid #333',
                      borderRadius: '10px',
                      fontSize: '14px',
                      color: '#e5e5e5',
                      resize: 'none',
                      outline: 'none',
                      minHeight: '200px'
                    }}
                    onFocus={(e) => e.target.style.borderColor = '#555'}
                    onBlur={(e) => e.target.style.borderColor = '#333'}
                  />
                  <p style={{ fontSize: '12px', color: '#666', marginTop: '8px', textAlign: 'right' }}>
                    {content.length} characters
                  </p>
                </div>
              </>
            ) : (
              <>
                {/* PDF Upload Area */}
                <div>
                  <label style={{ display: 'block', fontSize: '14px', fontWeight: 500, color: '#e5e5e5', marginBottom: '8px' }}>
                    PDF Document <span style={{ color: '#d97757' }}>*</span>
                  </label>
                  <div
                    onDrop={handleDrop}
                    onDragOver={handleDragOver}
                    onClick={() => fileInputRef.current?.click()}
                    style={{
                      padding: '48px 24px',
                      backgroundColor: '#2a2a2a',
                      border: `2px dashed ${uploadedFile ? '#d97757' : '#333'}`,
                      borderRadius: '10px',
                      textAlign: 'center',
                      cursor: 'pointer',
                      transition: 'border-color 0.2s'
                    }}
                  >
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf"
                      onChange={handleFileSelect}
                      style={{ display: 'none' }}
                    />
                    {uploadedFile ? (
                      <div>
                        <p style={{ fontSize: '16px', color: '#e5e5e5', marginBottom: '8px' }}>
                          📄 {uploadedFile.name}
                        </p>
                        <p style={{ fontSize: '14px', color: '#666' }}>
                          {(uploadedFile.size / 1024 / 1024).toFixed(2)} MB
                        </p>
                      </div>
                    ) : (
                      <div>
                        <p style={{ fontSize: '16px', color: '#666', marginBottom: '8px' }}>
                          📎 Drop PDF here or click to browse
                        </p>
                        <p style={{ fontSize: '13px', color: '#555' }}>
                          Maximum file size: 10MB
                        </p>
                      </div>
                    )}
                  </div>
                  {uploadedFile && (
                    <button
                      type="button"
                      onClick={() => {
                        setUploadedFile(null);
                        if (fileInputRef.current) {
                          fileInputRef.current.value = '';
                        }
                      }}
                      style={{
                        marginTop: '12px',
                        fontSize: '13px',
                        color: '#d97757',
                        background: 'none',
                        border: 'none',
                        cursor: 'pointer'
                      }}
                    >
                      Remove file
                    </button>
                  )}
                </div>

                {/* Upload Progress */}
                {isLoading && uploadProgress > 0 && (
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '8px' }}>
                      <span style={{ fontSize: '13px', color: '#666' }}>Uploading...</span>
                      <span style={{ fontSize: '13px', color: '#666' }}>{uploadProgress}%</span>
                    </div>
                    <div style={{ height: '4px', backgroundColor: '#333', borderRadius: '2px', overflow: 'hidden' }}>
                      <div
                        style={{
                          height: '100%',
                          width: `${uploadProgress}%`,
                          backgroundColor: '#d97757',
                          borderRadius: '2px',
                          transition: 'width 0.3s'
                        }}
                      />
                    </div>
                  </div>
                )}
              </>
            )}

            {/* Error Message */}
            {error && (
              <div style={{ padding: '12px 16px', backgroundColor: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.2)', borderRadius: '10px' }}>
                <p style={{ fontSize: '14px', color: '#ef4444' }}>{error}</p>
              </div>
            )}

            {/* Success Message */}
            {success && (
              <div style={{ padding: '12px 16px', backgroundColor: 'rgba(34, 197, 94, 0.1)', border: '1px solid rgba(34, 197, 94, 0.2)', borderRadius: '10px' }}>
                <p style={{ fontSize: '14px', color: '#22c55e' }}>{success}</p>
              </div>
            )}

            {/* Submit Button */}
            <button
              type="submit"
              disabled={isLoading || (activeTab === 'text' ? !content.trim() : !uploadedFile) || !dataset}
              style={{
                width: '100%',
                padding: '12px 16px',
                backgroundColor: isLoading || (activeTab === 'text' ? !content.trim() : !uploadedFile) || !dataset ? '#333' : '#d97757',
                color: '#fff',
                fontSize: '15px',
                fontWeight: 500,
                borderRadius: '10px',
                border: 'none',
                cursor: isLoading || (activeTab === 'text' ? !content.trim() : !uploadedFile) || !dataset ? 'not-allowed' : 'pointer',
                opacity: isLoading || (activeTab === 'text' ? !content.trim() : !uploadedFile) || !dataset ? 0.7 : 1
              }}
            >
              {isLoading ? (activeTab === 'text' ? 'Adding...' : 'Processing PDF...') : (activeTab === 'text' ? 'Add to Knowledge Base' : 'Upload PDF')}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
