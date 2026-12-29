import React, { useState } from 'react';
import { updateExam } from '../../api/examinerApi';
import { getApiError } from '../../utils/apiError';
import { formatWindow, getWindowState, toLocalInput, toUtc } from '../../utils/examWindow';

/** Shows an exam's test window and lets its manager change it. Saves only the dates, so the questions stay as they are. */
const ExamDates = ({ exam, onSaved }) => {
  const [editing, setEditing] = useState(false);
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  const open = () => {
    setStart(toLocalInput(exam.scheduled_start));
    setEnd(toLocalInput(exam.scheduled_end));
    setError(null);
    setEditing(true);
  };

  const save = async (e) => {
    e.preventDefault();
    if (start && end && end <= start) {
      setError('The end must be after the start');
      return;
    }
    try {
      setSaving(true);
      await updateExam(exam.id, { scheduled_start: toUtc(start), scheduled_end: toUtc(end) });
      await onSaved();
      setEditing(false);
    } catch (err) {
      setError(getApiError(err, 'The dates could not be saved'));
    } finally {
      setSaving(false);
    }
  };

  if (editing) {
    return (
      <form onSubmit={save} style={{ minWidth: 210 }} className="mt-1">
        <label className="d-block mb-1">
          From
          <input type="datetime-local" className="form-control form-control-sm" value={start} onChange={(e) => setStart(e.target.value)} />
        </label>
        <label className="d-block mb-2">
          To
          <input type="datetime-local" className="form-control form-control-sm" value={end} onChange={(e) => setEnd(e.target.value)} />
        </label>
        {error && <div className="text-danger mb-2">{error}</div>}
        <button type="submit" className="btn btn-sm btn-primary me-1" disabled={saving}>
          {saving ? 'Saving...' : 'Save dates'}
        </button>
        <button type="button" className="btn btn-sm btn-light" onClick={() => setEditing(false)} disabled={saving}>
          Cancel
        </button>
      </form>
    );
  }

  return (
    <div style={{ minWidth: 170 }}>
      {formatWindow(exam.scheduled_start, exam.scheduled_end)}
      {getWindowState(exam.scheduled_start, exam.scheduled_end) === 'ended' && (
        <span className="badge text-bg-danger ms-1">Test window ended</span>
      )}
      {exam.can_manage !== false && exam.status !== 'closed' && (
        <button type="button" id={`btn-dates-${exam.id}`} className="btn btn-link btn-sm p-0 d-block" onClick={open}>
          {exam.scheduled_start || exam.scheduled_end ? 'Change dates' : 'Set dates'}
        </button>
      )}
    </div>
  );
};

export default ExamDates;
