const DATE = { day: 'numeric', month: 'short', year: 'numeric' };
const TIME = { hour: 'numeric', minute: '2-digit' };

export const formatDateTime = (value) =>
  new Date(value).toLocaleString(undefined, { ...DATE, ...TIME });

/** "29 Dec 2026, 10:00 am to 12:00 pm", in the reader's own time. Works with only one end set. */
export const formatWindow = (start, end) => {
  if (start && end) {
    const sameDay = new Date(start).toDateString() === new Date(end).toDateString();
    const until = sameDay ? new Date(end).toLocaleTimeString(undefined, TIME) : formatDateTime(end);
    return `${formatDateTime(start)} to ${until}`;
  }
  if (start) return `From ${formatDateTime(start)}`;
  if (end) return `Until ${formatDateTime(end)}`;
  return 'Any time';
};

/** 'upcoming' | 'open' | 'ended'. The server makes the final decision when an exam is opened. */
export const getWindowState = (start, end, now = Date.now()) => {
  if (end && now >= new Date(end).getTime()) return 'ended';
  if (start && now < new Date(start).getTime()) return 'upcoming';
  return 'open';
};

/** Server time to the value of a datetime-local input, which has no timezone. */
export const toLocalInput = (value) => {
  if (!value) return '';
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

/** Value of a datetime-local input to UTC for the server, or null when empty. */
export const toUtc = (value) => (value ? new Date(value).toISOString() : null);
