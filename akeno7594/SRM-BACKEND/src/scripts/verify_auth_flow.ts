import 'dotenv/config';
import Fastify from 'fastify';
import cors from '@fastify/cors';
import jwt from '@fastify/jwt';
import { authRoutes } from '../routes/auth.js';
import { verifyOTP, getStoredOTP } from '../services/otp.js';

async function test() {
  console.log('🔄 Setting up test Fastify server...');
  const fastify = Fastify({ logger: false });
  
  await fastify.register(cors);
  await fastify.register(jwt, { secret: 'test-secret' });
  await fastify.register(authRoutes);

  await fastify.ready();

  const testEmail = 'srithas2004@gmail.com';
  const testReg = 'RA2231102020001';

  // Cleanup existing test user first
  const { supabase } = await import('../config/supabase.js');
  if (supabase) {
    console.log('🧹 Cleaning up existing test user from database...');
    await supabase.from('users').delete().eq('register_number', testReg);
  }

  console.log('\n1. Testing pre-registered alumnus registration...');
  const regRes = await fastify.inject({
    method: 'POST',
    url: '/auth/register',
    payload: {
      email: testEmail,
      registerNumber: testReg,
      role: 'alumni',
      name: 'Jayasritha S'
    }
  });

  console.log('Response Status:', regRes.statusCode);
  const regBody = JSON.parse(regRes.body);
  console.log('Response Body:', regBody);

  if (regRes.statusCode !== 200) {
    console.error('❌ Registration failed');
    process.exit(1);
  }

  // Retrieve the stored OTP programmatically for testing
  const otp = getStoredOTP(testEmail);
  console.log(`\nRetrieved active OTP code: ${otp}`);

  console.log('\n2. Testing OTP verification to complete registration...');
  const verifyRes = await fastify.inject({
    method: 'POST',
    url: '/auth/otp/verify',
    payload: {
      email: testEmail,
      code: otp
    }
  });

  console.log('Response Status:', verifyRes.statusCode);
  const verifyBody = JSON.parse(verifyRes.body);
  console.log('Response Body:', verifyBody);

  if (verifyRes.statusCode !== 200 || !verifyBody.token) {
    console.error('❌ OTP Verification failed');
    process.exit(1);
  }

  console.log('\n3. Testing passwordless OTP login send (existing user)...');
  const loginSendRes = await fastify.inject({
    method: 'POST',
    url: '/auth/otp/send',
    payload: {
      registerNumber: testReg
    }
  });

  console.log('Response Status:', loginSendRes.statusCode);
  const loginSendBody = JSON.parse(loginSendRes.body);
  console.log('Response Body:', loginSendBody);

  if (loginSendRes.statusCode !== 200) {
    console.error('❌ Login OTP send failed');
    process.exit(1);
  }

  const loginOtp = getStoredOTP(testEmail);
  console.log(`Retrieved active login OTP: ${loginOtp}`);

  console.log('\n4. Testing passwordless OTP login verification...');
  const loginVerifyRes = await fastify.inject({
    method: 'POST',
    url: '/auth/otp/verify',
    payload: {
      email: testEmail,
      code: loginOtp
    }
  });

  console.log('Response Status:', loginVerifyRes.statusCode);
  const loginVerifyBody = JSON.parse(loginVerifyRes.body);
  console.log('Response Body:', loginVerifyBody);

  if (loginVerifyRes.statusCode !== 200 || !loginVerifyBody.token) {
    console.error('❌ Login OTP verification failed');
    process.exit(1);
  }

  console.log('\n🎉 ALL TESTS PASSED SUCCESSFULLY! Verified pre-registered registration and passwordless OTP login flow.');
  process.exit(0);
}

test().catch(err => {
  console.error('❌ Test failed with error:', err);
  process.exit(1);
});
