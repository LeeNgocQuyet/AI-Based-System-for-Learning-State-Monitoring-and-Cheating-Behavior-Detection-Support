/**
 * EduFocus — Authentication (Backend API v1 + Offline Demo Fallback)
 */

import { MOCK_ACCOUNTS, findUser, addUser } from './data.js';
import { backendLogin, backendRegister, backendLogout, setAccessToken } from './backend-client.js';

const SESSION_KEY = 'edufocus-user';

function persistUser(user) {
  sessionStorage.setItem(SESSION_KEY, JSON.stringify(user));
  return user;
}

export function login(email, password) {
  if (!email || !password) {
    return { success: false, error: 'Vui lòng nhập đầy đủ thông tin.' };
  }

  const mock = MOCK_ACCOUNTS.find(
    a => a.email === email && a.password === password
  );
  if (mock) {
    setAccessToken(null);
    const user = persistUser({
      id: mock.id,
      name: mock.name,
      email: mock.email,
      role: mock.role,
      backendConnected: false,
    });
    return { success: true, user };
  }

  const registeredUser = findUser(email);
  if (registeredUser && registeredUser.password === password) {
    setAccessToken(null);
    const user = persistUser({
      id: registeredUser.id,
      name: registeredUser.name,
      email: registeredUser.email,
      role: registeredUser.role,
      backendConnected: false,
    });
    return { success: true, user };
  }

  return { success: false, error: 'Email hoặc mật khẩu không đúng.' };
}

export async function loginAsync(email, password) {
  if (!email || !password) {
    return { success: false, error: 'Vui lòng nhập đầy đủ thông tin.' };
  }

  // Try Backend /api/v1/auth/login first; fall back to local demo accounts if offline
  try {
    const apiUser = await backendLogin(email, password);
    persistUser(apiUser);
    return { success: true, user: apiUser, mode: 'backend' };
  } catch (err) {
    // If Backend explicitly rejected credentials (401/422), still allow built-in offline demo emails
    const localResult = login(email, password);
    if (localResult.success) {
      return { ...localResult, mode: 'demo' };
    }
    if (err && (err.status === 401 || err.status === 422)) {
      return { success: false, error: err.message || 'Thông tin đăng nhập chưa đúng.' };
    }
    return { success: false, error: 'Email hoặc mật khẩu không đúng (hoặc máy chủ chưa khởi động).' };
  }
}

export function logout() {
  sessionStorage.removeItem(SESSION_KEY);
  setAccessToken(null);
}

export async function logoutAsync() {
  await backendLogout();
  sessionStorage.removeItem(SESSION_KEY);
}

export function getCurrentUser() {
  try {
    const raw = sessionStorage.getItem(SESSION_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {
    console.warn('getCurrentUser error', e);
  }
  return null;
}

export function register(name, email, password, role = 'student') {
  if (!name || !email || !password) {
    return { success: false, error: 'Vui lòng điền đầy đủ thông tin.' };
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { success: false, error: 'Email không hợp lệ.' };
  }
  if (password.length < 8) {
    return { success: false, error: 'Mật khẩu phải có ít nhất 8 ký tự.' };
  }

  const existing = findUser(email);
  if (existing) {
    return { success: false, error: 'Email đã được sử dụng.' };
  }

  const newUser = {
    id: 'U' + Date.now(),
    name,
    email,
    password,
    role: 'student',
  };
  addUser(newUser);

  const user = persistUser({
    id: newUser.id,
    name: newUser.name,
    email: newUser.email,
    role: 'student',
    backendConnected: false,
  });
  return { success: true, user };
}

export async function registerAsync(name, email, password) {
  if (!name || !email || !password) {
    return { success: false, error: 'Vui lòng điền đầy đủ thông tin.' };
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { success: false, error: 'Email không hợp lệ.' };
  }
  if (password.length < 8) {
    return { success: false, error: 'Mật khẩu phải có ít nhất 8 ký tự.' };
  }

  try {
    await backendRegister(name, email, password);
    return { success: true, mode: 'backend' };
  } catch (err) {
    if (err && (err.status === 409 || err.status === 422 || err.status === 400)) {
      return { success: false, error: err.message || 'Không thể đăng ký tài khoản.' };
    }
    return register(name, email, password, 'student');
  }
}

export function sendForgotPassword(email) {
  if (!email) {
    return { success: false, error: 'Vui lòng nhập email.' };
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { success: false, error: 'Email không hợp lệ.' };
  }
  return { success: true };
}
