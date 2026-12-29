import React, { useEffect } from 'react';

/** Large view of one exam photo, with buttons (and arrow keys) to move through the photos on the page. */
const PhotoViewer = ({ photo, kindLabel, position, count, onMove, onDelete, onClose, busy }) => {
  const hasPrevious = position > 0;
  const hasNext = position < count - 1;

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowLeft' && hasPrevious) onMove(position - 1);
      if (e.key === 'ArrowRight' && hasNext) onMove(position + 1);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [hasPrevious, hasNext, position, onMove, onClose]);

  return (
    <div
      className="modal d-block"
      id="photo-viewer"
      role="dialog"
      aria-modal="true"
      aria-label={`Photo of ${photo.student_name}`}
      style={{ backgroundColor: 'rgba(0,0,0,0.75)', zIndex: 1060 }}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="modal-dialog modal-lg modal-dialog-centered">
        <div className="modal-content rounded-4">
          <div className="modal-header">
            <div style={{ minWidth: 0 }}>
              <h5 className="modal-title fw-bold text-dark text-truncate">{photo.student_name}</h5>
              <div className="text-muted small">{photo.exam_title}</div>
            </div>
            <button type="button" className="btn-close" aria-label="Close" onClick={onClose} />
          </div>
          <div className="modal-body p-0 bg-dark text-center">
            {photo.photo ? (
              <img
                src={photo.photo}
                alt={`${photo.student_name} during ${photo.exam_title}`}
                className="w-100"
                style={{ maxHeight: '60vh', objectFit: 'contain' }}
              />
            ) : (
              <div className="text-white py-5">No picture was taken, because the camera was off.</div>
            )}
          </div>
          <div className="modal-footer justify-content-between">
            <div className="small">
              <div className="fw-semibold text-dark">{kindLabel}</div>
              <div className="text-muted">{new Date(photo.created_at).toLocaleString()}</div>
            </div>
            <div className="d-flex align-items-center gap-2">
              <button type="button" className="btn btn-sm btn-outline-secondary" disabled={!hasPrevious} onClick={() => onMove(position - 1)}>
                Previous
              </button>
              <span className="text-muted small">{position + 1} of {count}</span>
              <button type="button" className="btn btn-sm btn-outline-secondary" disabled={!hasNext} onClick={() => onMove(position + 1)}>
                Next
              </button>
              <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={onDelete}>
                <i className="bi bi-trash me-1" />
                Delete
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default PhotoViewer;
