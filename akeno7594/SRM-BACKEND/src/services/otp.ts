import crypto from 'crypto';

// In-memory OTP store (replace with Redis/DB in production)
const otpStore = new Map<string, { code: string; expiresAt: number }>();

const OTP_EXPIRY_MS = parseInt(process.env.OTP_EXPIRY || '300') * 1000;

export function generateOTP(): string {
  return crypto.randomInt(100000, 999999).toString();
}

export function storeOTP(email: string, code: string): void {
  otpStore.set(email.toLowerCase(), {
    code,
    expiresAt: Date.now() + OTP_EXPIRY_MS,
  });
}

export function verifyOTP(email: string, code: string): boolean {
  const stored = otpStore.get(email.toLowerCase());
  if (!stored) return false;

  if (Date.now() > stored.expiresAt) {
    otpStore.delete(email.toLowerCase());
    return false;
  }

  if (stored.code !== code) return false;

  otpStore.delete(email.toLowerCase());
  return true;
}

export function isOTPExpired(email: string): boolean {
  const stored = otpStore.get(email.toLowerCase());
  if (!stored) return true;
  return Date.now() > stored.expiresAt;
}

export function getStoredOTP(email: string): string | null {
  const stored = otpStore.get(email.toLowerCase());
  return stored ? stored.code : null;
}
