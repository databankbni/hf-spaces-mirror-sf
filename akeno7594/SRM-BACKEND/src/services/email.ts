import 'dotenv/config';
import { Resend } from 'resend';

function getResend() {
  return new Resend(process.env.RESEND_API);
}

const FROM_EMAIL = process.env.FROM_EMAIL || 'SRM Connect <onboarding@resend.dev>';

// Dev fallback: if RESEND is in test mode, log OTP to console so dev flow still works
const DEV_FALLBACK = process.env.OTP_DEV_FALLBACK === 'true';


export async function sendOTPEmail(email: string, code: string): Promise<boolean> {
  // Always log OTP to console during development so we can test without a verified domain
  console.log(`\n🔑 [OTP] To: ${email} | Code: ${code}\n`);

  // If dev fallback mode is on, skip Resend and just pretend we sent
  if (DEV_FALLBACK) {
    console.warn('⚠️  OTP_DEV_FALLBACK=true — email NOT sent via Resend, logged above only.');
    return true;
  }

  const resend = getResend();
  const { data, error } = await resend.emails.send({
    from: FROM_EMAIL,
    to: email,
    subject: 'Your SRM Connect Verification Code',
    html: `
      <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto; padding: 32px; background: #f9f9f9; border-radius: 12px;">
        <div style="text-align: center; margin-bottom: 24px;">
          <h2 style="color: #1a1a2e; margin: 0; font-size: 22px;">SRM Connect</h2>
          <p style="color: #666; font-size: 13px; margin-top: 4px;">University Verification Portal</p>
        </div>
        <p style="color: #333; font-size: 15px;">Your one-time verification code is:</p>
        <div style="background: #1a1a2e; padding: 20px; text-align: center; border-radius: 10px; margin: 20px 0;">
          <span style="font-size: 36px; font-weight: bold; letter-spacing: 12px; color: #ffffff; font-family: monospace;">${code}</span>
        </div>
        <p style="color: #666; font-size: 13px; line-height: 1.6;">
          This code expires in <strong>10 minutes</strong>. Do not share it with anyone.<br/>
          If you didn't request this, you can safely ignore this email.
        </p>
        <hr style="border: none; border-top: 1px solid #eee; margin: 24px 0;" />
        <p style="color: #aaa; font-size: 11px; text-align: center;">© 2026 SRM Connect · SRM Institute of Science and Technology</p>
      </div>
    `,
  });

  if (error) {
    console.error(`❌ Resend error sending OTP to ${email}:`, error);
    // Surface the Resend error so callers can handle it properly
    throw new Error(`Email delivery failed: ${error.message}`);
  }

  console.log(`📧 OTP sent via Resend to ${email} [id: ${data?.id}]`);
  return true;
}

export async function sendWelcomeEmail(email: string, name: string): Promise<boolean> {
  console.log(`\n📬 [WELCOME] To: ${email} | Name: ${name}\n`);

  if (DEV_FALLBACK) {
    console.warn('⚠️  OTP_DEV_FALLBACK=true — welcome email NOT sent via Resend, logged above only.');
    return true;
  }

  const resend = getResend();
  const { data, error } = await resend.emails.send({
    from: FROM_EMAIL,
    to: email,
    subject: 'Welcome to SRM Connect!',
    html: `
      <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto; padding: 32px; background: #f9f9f9; border-radius: 12px;">
        <h2 style="color: #1a1a2e;">Welcome, ${name}!</h2>
        <p>Your account has been created successfully. You're now part of the SRM Connect community.</p>
        <p style="color: #666; font-size: 13px;">Start by exploring communities, events, and mentorship opportunities.</p>
        <p style="color: #aaa; font-size: 11px; margin-top: 24px; text-align: center;">© 2026 SRM Connect · SRM Institute of Science and Technology</p>
      </div>
    `,
  });

  if (error) {
    console.error(`❌ Resend error sending welcome email to ${email}:`, error);
    // Don't throw for welcome emails — non-critical
    return false;
  }

  console.log(`📧 Welcome email sent via Resend to ${email} [id: ${data?.id}]`);
  return true;
}

export async function sendPasswordResetEmail(email: string, resetLink: string): Promise<boolean> {
  console.log(`\n🔗 [RESET] To: ${email} | Link: ${resetLink}\n`);

  if (DEV_FALLBACK) {
    console.warn('⚠️  OTP_DEV_FALLBACK=true — reset email NOT sent via Resend, logged above only.');
    return true;
  }

  const resend = getResend();
  const { data, error } = await resend.emails.send({
    from: FROM_EMAIL,
    to: email,
    subject: 'Reset Your SRM Connect Password',
    html: `
      <div style="font-family: sans-serif; max-width: 480px; margin: 0 auto; padding: 32px; background: #f9f9f9; border-radius: 12px;">
        <h2 style="color: #1a1a2e;">Password Reset</h2>
        <p>Click the button below to reset your password:</p>
        <a href="${resetLink}" style="display: inline-block; background: #1a1a2e; color: white; padding: 12px 24px; text-decoration: none; border-radius: 8px; margin: 16px 0;">Reset Password</a>
        <p style="color: #666; font-size: 13px;">This link expires in 1 hour. If you didn't request this, ignore this email.</p>
        <p style="color: #aaa; font-size: 11px; margin-top: 24px; text-align: center;">© 2026 SRM Connect · SRM Institute of Science and Technology</p>
      </div>
    `,
  });

  if (error) {
    console.error(`❌ Resend error sending reset email to ${email}:`, error);
    throw new Error(`Email delivery failed: ${error.message}`);
  }

  console.log(`📧 Password reset email sent via Resend to ${email} [id: ${data?.id}]`);
  return true;
}
