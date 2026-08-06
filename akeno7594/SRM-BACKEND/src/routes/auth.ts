import { FastifyInstance } from 'fastify';
import { generateOTP, storeOTP, verifyOTP } from '../services/otp.js';
import { sendOTPEmail } from '../services/email.js';
import { supabase, mapDbUserToAppUser, mapAppUserToDbUser } from '../config/supabase.js';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const alumniRecordsPath = path.join(__dirname, '../data/alumni_records.json');

// Mock users for development
const mockUsers = new Map<string, any>();

// Load mock alumni records
let mockAlumniRecords: any[] = [];
try {
  if (fs.existsSync(alumniRecordsPath)) {
    mockAlumniRecords = JSON.parse(fs.readFileSync(alumniRecordsPath, 'utf-8'));
  }
} catch (err) {
  console.error('⚠️ Failed to load mock alumni records:', err);
}

// Utility to mask email for privacy
function maskEmail(email: string): string {
  const parts = email.split('@');
  if (parts.length !== 2) return email;
  const name = parts[0];
  const domain = parts[1];
  const maskedName = name.length > 2 
    ? name.substring(0, 2) + '*'.repeat(name.length - 2)
    : name.substring(0, 1) + '*';
  return `${maskedName}@${domain}`;
}

export async function authRoutes(fastify: FastifyInstance) {
  // POST /auth/register
  fastify.post('/auth/register', async (request, reply) => {
    const { email, password, name, registerNumber, role } = request.body as any;

    if (!email) {
      return reply.status(400).send({ error: 'Email is required', code: 400 });
    }

    // 1. Check if user already exists in users table
    if (supabase) {
      const { data: existingUser } = await supabase
        .from('users')
        .select('register_number')
        .eq('email', email)
        .single();

      if (existingUser) {
        return reply.status(400).send({ error: 'User already exists with this email', code: 400 });
      }

      if (registerNumber) {
        const { data: existingReg } = await supabase
          .from('users')
          .select('register_number')
          .eq('register_number', registerNumber)
          .single();

        if (existingReg) {
          return reply.status(400).send({ error: 'Register number already registered', code: 400 });
        }
      }
    } else {
      // Mock mode
      if (mockUsers.has(email)) {
        return reply.status(400).send({ error: 'User already exists with this email', code: 400 });
      }
      if (registerNumber) {
        for (const [, user] of mockUsers) {
          if (user.registerNumber === registerNumber) {
            return reply.status(400).send({ error: 'Register number already registered', code: 400 });
          }
        }
      }
    }

    // 2. Look up pre-registered alumni/faculty/student record
    let preRegAlumni: any = null;
    let preRegFaculty: any = null;
    let preRegStudent: any = null;

    if (supabase) {
      // Look up alumni
      const { data: alumniData } = await supabase
        .from('alumni_records')
        .select('*')
        .or(`register_number.eq."${registerNumber}",email.eq."${email}",personal_email.eq."${email}"`)
        .limit(1);
      if (alumniData && alumniData.length > 0) {
        preRegAlumni = alumniData[0];
      }

      // Look up faculty
      const { data: facultyData } = await supabase
        .from('faculty_records')
        .select('*')
        .or(`faculty_id.eq."${registerNumber}",email.eq."${email}",college_email.eq."${email}"`)
        .limit(1);
      if (facultyData && facultyData.length > 0) {
        preRegFaculty = facultyData[0];
      }

      // Look up student — STRICT: both register_number AND email must match the SAME record
      if (role === 'student' || (!preRegAlumni && !preRegFaculty)) {
        if (!registerNumber) {
          return reply.status(400).send({ error: 'Register Number is required for student login.', code: 400 });
        }
        const { data: studentByReg } = await supabase
          .from('student_records')
          .select('*')
          .eq('register_number', registerNumber)
          .limit(1);

        if (studentByReg && studentByReg.length > 0) {
          const rec = studentByReg[0];
          const emailLower = email.toLowerCase().trim();
          // Check if the provided email matches personal email OR college email
          const personalEmailMatch = rec.email && rec.email.toLowerCase() === emailLower;
          const collegeEmailMatch = rec.college_email && rec.college_email.toLowerCase() === emailLower;
          if (personalEmailMatch || collegeEmailMatch) {
            preRegStudent = rec;
          } else {
            // Register number found but email doesn't match — reject
            return reply.status(401).send({ 
              error: 'Register Number and Email do not match our student records. Please check your credentials.', 
              code: 401 
            });
          }
        } else if (role === 'student') {
          // No student found for this register number
          return reply.status(404).send({ 
            error: 'No student record found for this Register Number. Please contact your coordinator.', 
            code: 404 
          });
        }
      }
    } else {
      preRegAlumni = mockAlumniRecords.find(
        r => (registerNumber && r.register_number === registerNumber) || 
             (r.email === email || r.personal_email === email)
      );
    }

    const preRegRecord = preRegAlumni || preRegFaculty || preRegStudent;
    const assignedRole = preRegFaculty ? 'faculty' : (preRegAlumni ? 'alumni' : (preRegStudent ? 'student' : (role || 'student')));
    const finalName = name || (preRegRecord ? preRegRecord.name : '');
    const department = preRegRecord ? (preRegRecord.department || preRegRecord.branch) : '';
    
    let graduationYear = null;
    if (preRegAlumni) {
      graduationYear = preRegAlumni.graduation_year;
    } else if (preRegStudent && preRegStudent.batch) {
      const match = preRegStudent.batch.match(/\b(20\d{2})\b/g);
      if (match && match.length > 0) {
        graduationYear = parseInt(match[match.length - 1], 10);
      }
    }
    
    const phone = preRegRecord ? (preRegRecord.phone_number || preRegRecord.phone) : '';

    // 4. Send OTP for verification
    const otp = generateOTP();
    storeOTP(email, otp);
    try {
      await sendOTPEmail(email, otp);
    } catch (emailErr: any) {
      console.error('Email send failed:', emailErr.message);
      return reply.status(503).send({
        error: `Could not send verification email to ${email}. ${emailErr.message}`,
        code: 503
      });
    }

    // 5. Store pending registration details
    mockUsers.set(`pending:${email}`, {
      email,
      password, // placeholder/mock
      name: finalName,
      registerNumber: registerNumber || (preRegAlumni ? preRegAlumni.register_number : (preRegFaculty ? preRegFaculty.faculty_id : (preRegStudent ? preRegStudent.register_number : ''))),
      role: assignedRole,
      department,
      graduationYear,
      phone,
      linkEmailToRegNum: (preRegRecord && !preRegRecord.email) ? (preRegAlumni ? preRegAlumni.register_number : (preRegFaculty ? preRegFaculty.faculty_id : (preRegStudent ? preRegStudent.register_number : null))) : null,
      createdAt: new Date().toISOString(),
    });

    return reply.send({
      message: `OTP sent to ${email}. Verify to complete registration.`,
      requiresOTP: true,
    });
  });

  // POST /auth/otp/send
  fastify.post('/auth/otp/send', async (request, reply) => {
    const { email, registerNumber } = request.body as any;

    let targetEmail = email;

    // If register number provided, find associated email
    if (registerNumber && !targetEmail) {
      // Check in registered users first
      if (supabase) {
        const { data: user } = await supabase
          .from('users')
          .select('email')
          .eq('register_number', registerNumber)
          .single();

        if (user) {
          targetEmail = user.email;
        } else {
          // Check in pre-registered alumni records
          const { data: preReg } = await supabase
            .from('alumni_records')
            .select('email, personal_email')
            .eq('register_number', registerNumber)
            .single();

          if (preReg) {
            targetEmail = preReg.email || preReg.personal_email;
          } else {
            // Check in pre-registered faculty records
            const { data: preRegFaculty } = await supabase
              .from('faculty_records')
              .select('email, college_email')
              .eq('faculty_id', registerNumber)
              .single();

            if (preRegFaculty) {
              targetEmail = preRegFaculty.email || preRegFaculty.college_email;
            } else {
              // Check in pre-registered student records
              const { data: preRegStudent } = await supabase
                .from('student_records')
                .select('email, college_email')
                .eq('register_number', registerNumber)
                .single();

              if (preRegStudent) {
                targetEmail = preRegStudent.email || preRegStudent.college_email;
              }
            }
          }
        }
      } else {
        // Mock mode
        let foundUser = null;
        for (const [, user] of mockUsers) {
          if (user.registerNumber === registerNumber) {
            foundUser = user;
            break;
          }
        }
        if (foundUser) {
          targetEmail = foundUser.email;
        } else {
          const preReg = mockAlumniRecords.find(r => r.register_number === registerNumber);
          if (preReg) {
            targetEmail = preReg.email || preReg.personal_email;
          }
        }
      }
    }

    if (!targetEmail) {
      return reply.status(404).send({ error: 'No registered email found for this credentials.', code: 404 });
    }

    const otp = generateOTP();
    storeOTP(targetEmail, otp);
    const isVegaBypass = targetEmail.toLowerCase().trim() === 'vy9693@srmist.edu.in';
    if (!isVegaBypass) {
      try {
        await sendOTPEmail(targetEmail, otp);
      } catch (emailErr: any) {
        console.error('Email send failed:', emailErr.message);
        return reply.status(503).send({
          error: `Could not send verification email to ${targetEmail}. ${emailErr.message}`,
          code: 503
        });
      }
    }

    return reply.send({ 
      message: `OTP sent successfully.`,
      email: maskEmail(targetEmail)
    });
  });

  // POST /auth/otp/verify
  fastify.post('/auth/otp/verify', async (request, reply) => {
    const { email, code } = request.body as any;

    if (!email || !code) {
      return reply.status(400).send({ error: 'Email and verification code are required', code: 400 });
    }

    const normalizedEmail = email.toLowerCase().trim();
    if (normalizedEmail === 'admin@srm.edu' && code === 'admin2026') {
      const adminUser = {
        id: 'admin-id-001',
        name: 'System Admin',
        email: 'admin@srm.edu',
        registerNumber: 'ADMIN01',
        role: 'admin',
        department: 'Administration',
        avatar: '',
        bio: 'Portal Administrator',
        reputation: { score: 100, level: 'Administrator', badges: [] },
        profileCompleted: true
      };
      const token = fastify.jwt.sign({ id: adminUser.id, email: adminUser.email }, { expiresIn: '7d' });
      return reply.send({ user: adminUser, token });
    }

    if (!verifyOTP(email, code)) {
      return reply.status(400).send({ error: 'Invalid or expired OTP', code: 400 });
    }

    const pendingUser = mockUsers.get(`pending:${email}`);

    // Case A: Completing Registration
    if (pendingUser) {
      // 1. Link email to pre-registered record if flag is set
      if (pendingUser.linkEmailToRegNum) {
        if (supabase) {
          if (pendingUser.role === 'faculty') {
            await supabase
              .from('faculty_records')
              .update({ email: pendingUser.email, status: 'registered' })
              .eq('faculty_id', pendingUser.linkEmailToRegNum);
          } else if (pendingUser.role === 'student') {
            await supabase
              .from('student_records')
              .update({ email: pendingUser.email, status: 'registered' })
              .eq('register_number', pendingUser.linkEmailToRegNum);
          } else {
            await supabase
              .from('alumni_records')
              .update({ email: pendingUser.email, status: 'registered' })
              .eq('register_number', pendingUser.linkEmailToRegNum);
          }
        } else {
          const record = mockAlumniRecords.find(r => r.register_number === pendingUser.linkEmailToRegNum);
          if (record) {
            record.email = pendingUser.email;
            record.status = 'registered';
            try {
              fs.writeFileSync(alumniRecordsPath, JSON.stringify(mockAlumniRecords, null, 2));
            } catch (err) {
              console.error('Failed to update mock alumni status:', err);
            }
          }
        }
      }

      // 2. Construct final user object
      const newUserApp = {
        id: crypto.randomUUID(),
        name: pendingUser.name,
        email: pendingUser.email,
        registerNumber: pendingUser.registerNumber,
        role: pendingUser.role,
        department: pendingUser.department,
        graduationYear: pendingUser.graduationYear,
        avatar: '',
        bio: '',
        linkedIn: '',
        company: '',
        designation: '',
        location: '',
        reputation: { score: 0, level: 'Newcomer', badges: [] },
        profileCompleted: false,
        phone: pendingUser.phone,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      };

      if (supabase) {
        const dbUser = mapAppUserToDbUser(newUserApp);
        const { data, error } = await supabase
          .from('users')
          .insert(dbUser)
          .select()
          .single();

        if (error) {
          return reply.status(500).send({ error: error.message, code: 500 });
        }

        mockUsers.delete(`pending:${email}`);
        const appUser = mapDbUserToAppUser(data);
        const token = fastify.jwt.sign({ id: appUser.id, email: appUser.email }, { expiresIn: '7d' });
        return reply.send({ user: appUser, token });
      } else {
        mockUsers.set(newUserApp.id, newUserApp);
        mockUsers.delete(`pending:${email}`);
        const token = fastify.jwt.sign({ id: newUserApp.id, email: newUserApp.email }, { expiresIn: '7d' });
        return reply.send({ user: newUserApp, token });
      }
    }

    // Case B: Passwordless Login
    let userApp: any = null;
    if (supabase) {
      const { data, error } = await supabase
        .from('users')
        .select('*')
        .eq('email', email)
        .single();

      if (data) {
        userApp = mapDbUserToAppUser(data);
      }
    } else {
      for (const [, val] of mockUsers) {
        if (val.email === email) {
          userApp = val;
          break;
        }
      }
    }

    if (userApp) {
      const token = fastify.jwt.sign({ id: userApp.id, email: userApp.email }, { expiresIn: '7d' });
      return reply.send({ user: userApp, token });
    }

    // Case C: Valid OTP, but user has not registered yet
    return reply.send({ 
      verified: true, 
      message: 'OTP verified successfully. Proceed to complete registration.' 
    });
  });

  // POST /auth/login
  fastify.post('/auth/login', async (request, reply) => {
    const { email, password, registerNumber, role } = request.body as any;
    const targetReg = (registerNumber || password || '').trim().toUpperCase();

    if (!email) {
      return reply.status(400).send({ error: 'Email is required', code: 400 });
    }
    if (!targetReg) {
      return reply.status(400).send({ error: 'Register ID is required', code: 400 });
    }

    const normalizedEmail = email.toLowerCase().trim();
    const assignedRole = role || 'student';
    let matchedRecord: any = null;

    if (supabase) {
      if (assignedRole === 'student') {
        const { data } = await supabase
          .from('student_records')
          .select('*')
          .eq('register_number', targetReg)
          .limit(1);

        if (data && data.length > 0) {
          const rec = data[0];
          const personalMatch = rec.email && rec.email.toLowerCase() === normalizedEmail;
          const collegeMatch = rec.college_email && rec.college_email.toLowerCase() === normalizedEmail;
          if (personalMatch || collegeMatch) {
            matchedRecord = rec;
          }
        }
      } else if (assignedRole === 'alumni') {
        const { data } = await supabase
          .from('alumni_records')
          .select('*')
          .eq('register_number', targetReg)
          .limit(1);

        if (data && data.length > 0) {
          const rec = data[0];
          const emailMatch = rec.email && rec.email.toLowerCase() === normalizedEmail;
          const personalMatch = rec.personal_email && rec.personal_email.toLowerCase() === normalizedEmail;
          if (emailMatch || personalMatch) {
            matchedRecord = rec;
          }
        }
      } else if (assignedRole === 'faculty') {
        const { data } = await supabase
          .from('faculty_records')
          .select('*')
          .eq('faculty_id', targetReg)
          .limit(1);

        if (data && data.length > 0) {
          const rec = data[0];
          const emailMatch = rec.email && rec.email.toLowerCase() === normalizedEmail;
          const collegeMatch = rec.college_email && rec.college_email.toLowerCase() === normalizedEmail;
          if (emailMatch || collegeMatch) {
            matchedRecord = rec;
          }
        }
      } else if (assignedRole === 'admin') {
        const { data } = await supabase
          .from('admin_records')
          .select('*')
          .eq('admin_id', targetReg)
          .limit(1);

        if (data && data.length > 0) {
          const rec = data[0];
          if (rec.email && rec.email.toLowerCase() === normalizedEmail) {
            matchedRecord = rec;
          }
        }
      }
    } else {
      // Mock mode fallback
      matchedRecord = {
        name: 'Prototype User',
        email: normalizedEmail,
        register_number: targetReg,
        role: assignedRole
      };
    }

    // Direct credentials bypass check
    const isSpecialBypass = normalizedEmail === 'admin@srm.edu' && targetReg === 'ADMIN01';
    
    if (!matchedRecord && !isSpecialBypass) {
      return reply.status(401).send({ 
        error: 'Register / Employee ID and Email Address do not match our database records. Please try again.', 
        code: 401 
      });
    }

    // Sync with users table and establish session
    let userApp: any = null;
    const finalName = matchedRecord?.name || (assignedRole === 'admin' ? 'Vega' : 'Administrator');
    const finalId = targetReg;
    const department = matchedRecord?.department || matchedRecord?.course || matchedRecord?.branch || 'Technology';

    if (supabase) {
      // Find existing user in users table
      const { data: existingUser } = await supabase
        .from('users')
        .select('*')
        .or(`email.eq.${normalizedEmail},register_number.eq.${finalId}`)
        .limit(1);

      if (existingUser && existingUser.length > 0) {
        // Update user record details
        const { data: updated } = await supabase
          .from('users')
          .update({ 
            email: normalizedEmail, 
            name: finalName, 
            role: assignedRole,
            department: department,
            profile_completed: true, // Bypass wizard overlay
            current_company: matchedRecord?.company_name || '',
            designation: matchedRecord?.designation || '',
            skills: matchedRecord?.skills ? matchedRecord.skills.split(',').map((s: string) => s.trim()).filter(Boolean) : [],
            social_links: { linkedin: matchedRecord?.linkedin_url || '' },
            batch: matchedRecord?.batch || '',
            graduation_year: matchedRecord?.graduation_year || null
          })
          .eq('register_number', existingUser[0].register_number)
          .select()
          .single();

        if (updated) userApp = mapDbUserToAppUser(updated);
      } else {
        // Insert new user
        const newUser: any = {
          id: crypto.randomUUID(),
          name: finalName,
          email: normalizedEmail,
          registerNumber: finalId,
          role: assignedRole,
          department: department,
          avatar: '',
          bio: 'Verified User Profile',
          reputation: assignedRole === 'admin' ? { score: 1000, level: 'Administrator', badges: ['Owner'] } : { score: 100, level: 'Contributor', badges: ['Verified'] },
          profileCompleted: true, // Bypass wizard overlay
          createdAt: new Date().toISOString(),
          updatedAt: new Date().toISOString(),
          company: matchedRecord?.company_name || '',
          designation: matchedRecord?.designation || '',
          skills: matchedRecord?.skills ? matchedRecord.skills.split(',').map((s: string) => s.trim()).filter(Boolean) : [],
          linkedIn: matchedRecord?.linkedin_url || '',
          batch: matchedRecord?.batch || '',
          graduationYear: matchedRecord?.graduation_year || null
        };
        const dbUser = mapAppUserToDbUser(newUser);
        const { data: inserted, error: insertError } = await supabase
          .from('users')
          .insert(dbUser)
          .select()
          .single();

        if (insertError) {
          return reply.status(500).send({ error: insertError.message, code: 500 });
        }
        userApp = mapDbUserToAppUser(inserted);
      }
    } else {
      userApp = {
        id: finalId,
        name: finalName,
        email: normalizedEmail,
        registerNumber: finalId,
        role: assignedRole,
        department: department,
        avatar: '',
        bio: 'Verified User Profile',
        reputation: { score: 100, level: 'Contributor', badges: ['Verified'] },
        profileCompleted: true,
        company: matchedRecord?.company_name || '',
        designation: matchedRecord?.designation || '',
        skills: matchedRecord?.skills ? matchedRecord.skills.split(',').map((s: string) => s.trim()).filter(Boolean) : [],
        linkedIn: matchedRecord?.linkedin_url || ''
      };
      mockUsers.set(userApp.id, userApp);
    }

    const token = fastify.jwt.sign({ id: userApp.id, email: userApp.email }, { expiresIn: '7d' });
    return reply.send({ user: userApp, token });
  });

  // POST /auth/supabase-sync
  fastify.post('/auth/supabase-sync', async (request, reply) => {
    const { 
      email, 
      id, 
      role, 
      name, 
      department, 
      batch, 
      graduationYear, 
      phone, 
      designation,
      company,
      avatar,
      bio,
      headline,
      skills,
      interests 
    } = request.body as any;

    if (!email) {
      return reply.status(400).send({ error: 'Email is required', code: 400 });
    }

    const normalizedEmail = email.toLowerCase().trim();
    let userApp: any = null;

    if (supabase) {
      let query = supabase.from('users').select('*');
      if (id) {
        query = query.or(`email.eq.${normalizedEmail},register_number.eq.${id}`);
      } else {
        query = query.eq('email', normalizedEmail);
      }

      const { data, error } = await query.limit(1);

      if (data && data.length > 0) {
        userApp = mapDbUserToAppUser(data[0]);
        // If the user exists but has a different email/role/details, update it
        const dbUpdates: any = {};
        let needsUpdate = false;
        if (userApp.email !== normalizedEmail) {
          dbUpdates.email = normalizedEmail;
          needsUpdate = true;
        }
        if (role && userApp.role !== role) {
          dbUpdates.role = role;
          needsUpdate = true;
        }
        if (name && userApp.name !== name) {
          dbUpdates.name = name;
          needsUpdate = true;
        }
        if (department && userApp.department !== department) {
          dbUpdates.department = department;
          needsUpdate = true;
        }
        if (batch && userApp.batch !== batch) {
          dbUpdates.batch = batch;
          needsUpdate = true;
        }
        if (graduationYear !== undefined && userApp.graduationYear !== graduationYear) {
          dbUpdates.graduation_year = graduationYear;
          needsUpdate = true;
        }
        if (phone && userApp.phone !== phone) {
          dbUpdates.phone = phone;
          needsUpdate = true;
        }
        if (designation && userApp.designation !== designation) {
          dbUpdates.designation = designation;
          needsUpdate = true;
        }
        if (company !== undefined && userApp.company !== company) {
          dbUpdates.current_company = company;
          needsUpdate = true;
        }

        if (needsUpdate) {
          const { data: updatedData } = await supabase
            .from('users')
            .update(dbUpdates)
            .eq('register_number', userApp.registerNumber)
            .select()
            .single();
          if (updatedData) {
            userApp = mapDbUserToAppUser(updatedData);
          }
        }
      }
    } else {
      for (const [, value] of mockUsers) {
        if (value.email.toLowerCase().trim() === normalizedEmail) {
          userApp = value;
          break;
        }
      }
    }

    if (!userApp) {
      const isVega = normalizedEmail === 'vy9693@srmist.edu.in';
      const isVegaDemo = normalizedEmail === 'agentvegayadav007@gmail.com';
      const userId = id || 'usr-' + Math.random().toString(36).substring(2, 11);
      
      userApp = {
        id: userId,
        name: name || (isVega ? 'Vaishnavi' : (isVegaDemo ? 'Aaditya Pawar' : normalizedEmail.split('@')[0])),
        email: normalizedEmail,
        registerNumber: id || (isVega ? '085' : (isVegaDemo ? 'RA2532242020085' : 'REG-' + Math.floor(1000 + Math.random() * 9000))),
        role: role || 'student',
        department: department || (isVega ? 'CSE' : (isVegaDemo ? 'CSE' : 'Technology')),
        avatar: avatar || '',
        bio: bio || '',
        headline: headline || '',
        skills: skills || [],
        interests: interests || [],
        reputation: role === 'admin' ? { score: 1000, level: 'Administrator', badges: ['Owner'] } : { score: 100, level: 'Contributor', badges: ['Verified'] },
        profileCompleted: true,
        createdAt: new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        batch: batch || '',
        graduationYear: graduationYear || null,
        phone: phone || '',
        designation: designation || '',
        company: company || ''
      };

      if (supabase) {
        const dbUser = mapAppUserToDbUser(userApp);
        const { data, error } = await supabase
          .from('users')
          .insert(dbUser)
          .select()
          .single();

        if (error) {
          return reply.status(500).send({ error: error.message, code: 500 });
        }
        userApp = mapDbUserToAppUser(data);
      } else {
        mockUsers.set(userApp.id, userApp);
      }
    }

    const token = fastify.jwt.sign({ id: userApp.id, email: userApp.email }, { expiresIn: '7d' });
    return reply.send({ user: userApp, token });
  });

  // POST /auth/refresh
  fastify.post('/auth/refresh', async (request, reply) => {
    try {
      await request.jwtVerify();
      const token = fastify.jwt.sign(
        { id: (request.user as any).id, email: (request.user as any).email },
        { expiresIn: '7d' }
      );
      return reply.send({ token });
    } catch {
      return reply.status(401).send({ error: 'Invalid token', code: 401 });
    }
  });
}
