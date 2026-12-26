import React, { createContext, useState, useEffect, useContext, useCallback, useRef } from 'react';
import {
  loginUser as apiLoginUser,
  registerUser as apiRegisterUser,
  refreshAccessToken as apiRefreshAccessToken,
  logoutUser as apiLogoutUser,
  setStoredRefreshToken,
  getStoredRefreshToken,
} from '../api/authApi';
import { setMemoryToken, registerLogoutCallback, setInitializationPromise } from '../api/axiosInstance';

const AuthContext = createContext(null);

// ---- Inactivity (idle) logout --------------------------------------------
// The access token is renewed silently with the refresh token, so token expiry
// alone never ends a session. We log the user out after a period with no real
// user activity. The timeout comes from the backend (idle_timeout_seconds).
const LAST_ACTIVITY_KEY = 'exam_portal_last_activity';
const IDLE_TIMEOUT_KEY = 'exam_portal_idle_timeout_seconds';
export const LOGOUT_REASON_KEY = 'exam_portal_logout_reason';
const ACTIVITY_EVENTS = ['mousemove', 'mousedown', 'keydown', 'wheel', 'scroll', 'touchstart'];
const ACTIVITY_WRITE_THROTTLE_MS = 5000;
const IDLE_CHECK_INTERVAL_MS = 5000;

const markActivity = () => {
  localStorage.setItem(LAST_ACTIVITY_KEY, String(Date.now()));
};

const getIdleTimeoutMs = () => {
  const seconds = Number(localStorage.getItem(IDLE_TIMEOUT_KEY));
  return Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : null;
};

const isIdleExpired = () => {
  const timeoutMs = getIdleTimeoutMs();
  const last = Number(localStorage.getItem(LAST_ACTIVITY_KEY));
  if (!timeoutMs || !last) return false;
  return Date.now() - last >= timeoutMs;
};

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(null);
  const [loading, setLoading] = useState(true);

  // Derived user role (e.g. 'student', 'examiner', 'admin')
  const role = user?.role || user?.user?.role || null;
  const isAuthenticated = Boolean(user && token);

  // Helper to extract user info from response payload
  const handleAuthSuccess = (responseData) => {
    const accessToken = responseData?.access_token || responseData?.token || null;
    const userInfo = responseData?.user || responseData?.data?.user || responseData?.userInfo || responseData;

    setToken(accessToken);
    setMemoryToken(accessToken);

    if (responseData?.idle_timeout_seconds) {
      localStorage.setItem(IDLE_TIMEOUT_KEY, String(responseData.idle_timeout_seconds));
    }

    if (userInfo && typeof userInfo === 'object') {
      setUser(userInfo);
    }
    return { token: accessToken, user: userInfo, role: userInfo?.role };
  };

  const clearAuthState = useCallback(() => {
    setUser(null);
    setToken(null);
    setMemoryToken(null);
    setStoredRefreshToken(null);
    localStorage.removeItem(LAST_ACTIVITY_KEY);
  }, []);

  // Silent refresh token on initial application mount
  const initializeAuth = useCallback(async () => {
    setLoading(true);

    // The app was closed/reloaded after the user had already been idle too long:
    // revoke the session on the server instead of silently refreshing it.
    if (getStoredRefreshToken() && isIdleExpired()) {
      try {
        await apiLogoutUser();
      } catch {
        // ignore — we clear local state regardless
      }
      sessionStorage.setItem(LOGOUT_REASON_KEY, 'idle');
      clearAuthState();
      setLoading(false);
      return;
    }

    try {
      // Expose the refresh promise to the axios interceptor so concurrent requests
      // during app boot will queue behind this single initialization, not race.
      const refreshPromise = apiRefreshAccessToken();
      setInitializationPromise(refreshPromise);
      const data = await refreshPromise;
      handleAuthSuccess(data);
    } catch (err) {
      // Session expired or no active refresh cookie / stored token present
      clearAuthState();
    } finally {
      setInitializationPromise(null);
      setLoading(false);
    }
  }, [clearAuthState]);

  useEffect(() => {
    initializeAuth();
    // Register clear state callback for Axios 401 interceptor
    registerLogoutCallback(clearAuthState);
  }, [initializeAuth, clearAuthState]);

  const login = async (credentials) => {
    const data = await apiLoginUser(credentials);
    markActivity();
    sessionStorage.removeItem(LOGOUT_REASON_KEY);
    return handleAuthSuccess(data);
  };

  const register = async (userData) => {
    const data = await apiRegisterUser(userData);
    return data;
  };

  const logout = async () => {
    try {
      await apiLogoutUser();
    } catch (err) {
      console.warn('Logout request failed or session already expired', err);
    } finally {
      clearAuthState();
    }
  };

  // Track user activity and log out after the idle timeout.
  const logoutRef = useRef(logout);
  logoutRef.current = logout;

  // Pages such as a live exam can pause idle logout while they are mounted.
  const idleSuspendCount = useRef(0);
  const suspendIdleLogout = useCallback(() => {
    idleSuspendCount.current += 1;
    markActivity();
    return () => {
      idleSuspendCount.current -= 1;
      // Start a fresh idle window when the page (e.g. the exam) is left.
      markActivity();
    };
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return undefined;

    let lastWrite = 0;
    const onActivity = () => {
      const now = Date.now();
      if (now - lastWrite >= ACTIVITY_WRITE_THROTTLE_MS) {
        lastWrite = now;
        markActivity();
      }
    };

    let loggingOut = false;
    const checkIdle = () => {
      if (idleSuspendCount.current > 0) {
        // Paused (e.g. during an exam): keep the activity time current so a
        // reload or another tab does not treat the user as idle.
        markActivity();
        return;
      }
      if (loggingOut || !isIdleExpired()) return;
      loggingOut = true;
      sessionStorage.setItem(LOGOUT_REASON_KEY, 'idle');
      logoutRef.current();
    };

    // Another tab logged out (refresh token removed) -> log out here too.
    const onStorage = (e) => {
      if (e.key === 'exam_portal_refresh_token' && !e.newValue) {
        clearAuthState();
      }
    };

    const onVisibility = () => {
      if (document.visibilityState === 'visible') checkIdle();
    };

    if (!localStorage.getItem(LAST_ACTIVITY_KEY)) markActivity();
    ACTIVITY_EVENTS.forEach((evt) => window.addEventListener(evt, onActivity, { passive: true }));
    window.addEventListener('storage', onStorage);
    document.addEventListener('visibilitychange', onVisibility);
    const intervalId = setInterval(checkIdle, IDLE_CHECK_INTERVAL_MS);

    return () => {
      ACTIVITY_EVENTS.forEach((evt) => window.removeEventListener(evt, onActivity));
      window.removeEventListener('storage', onStorage);
      document.removeEventListener('visibilitychange', onVisibility);
      clearInterval(intervalId);
    };
  }, [isAuthenticated, clearAuthState]);

  const refreshToken = async () => {
    try {
      const data = await apiRefreshAccessToken();
      return handleAuthSuccess(data);
    } catch (err) {
      clearAuthState();
      throw err;
    }
  };

  const updateUser = (updates) => {
    setUser(prev => ({ ...prev, ...updates }));
  };

  const value = {
    user,
    token,
    role,
    isAuthenticated,
    loading,
    login,
    register,
    logout,
    refreshToken,
    updateUser,
    suspendIdleLogout,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

/**
 * Pause the inactivity logout while the calling component is mounted.
 * Used on exam-taking pages so students are not logged out mid-exam.
 */
export const useSuspendIdleLogout = () => {
  const { suspendIdleLogout } = useAuth();
  useEffect(() => suspendIdleLogout(), [suspendIdleLogout]);
};

export default AuthContext;
