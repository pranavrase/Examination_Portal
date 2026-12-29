import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';

const SCRIPT = /\/assets\/index-[^"']+\.js/;
const EXAM_PAGE = /^\/(student\/exam\/[^/]+\/(live|coding)|coding-exam\/)/;
const CHECK_EVERY_MS = 30000;

/**
 * A tab that stays open keeps running the version it first loaded, even after a new one is
 * deployed. When the user moves to another page, load the new version. Never during an exam.
 */
const AppUpdateCheck = () => {
  const { pathname } = useLocation();
  const lastCheck = useRef(Date.now());

  useEffect(() => {
    const current = document.querySelector('script[src*="/assets/index-"]')?.src.match(SCRIPT)?.[0];
    if (!current || EXAM_PAGE.test(pathname) || Date.now() - lastCheck.current < CHECK_EVERY_MS) return undefined;
    lastCheck.current = Date.now();

    let active = true;
    fetch('/', { cache: 'no-store' })
      .then((res) => (res.ok ? res.text() : ''))
      .then((html) => {
        const latest = html.match(SCRIPT)?.[0];
        // Reload once per version, so a half-updated server cannot cause a loop
        if (active && latest && latest !== current && sessionStorage.getItem('reloadedFor') !== latest) {
          sessionStorage.setItem('reloadedFor', latest);
          window.location.reload();
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [pathname]);

  return null;
};

export default AppUpdateCheck;
