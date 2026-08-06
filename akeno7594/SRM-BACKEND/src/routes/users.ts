import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, mapDbUserToAppUser, mapAppUserToDbUser } from '../config/supabase.js';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const alumniRecordsPath = path.join(__dirname, '../data/alumni_records.json');

let mockAlumni: any[] = [];
try {
  if (fs.existsSync(alumniRecordsPath)) {
    mockAlumni = JSON.parse(fs.readFileSync(alumniRecordsPath, 'utf-8'));
  }
} catch (e) {}

export async function userRoutes(fastify: FastifyInstance) {
  // GET /api/users - List all users
  fastify.get('/api/users', async (request, reply) => {
    let result: any[] = [];
    if (supabase) {
      const { data, error } = await supabase
        .from('users')
        .select('*')
        .order('created_at', { ascending: false });

      if (!error && data) {
        result = data.map(mapDbUserToAppUser);
      }
    }

    if (result.length <= 1) {
      const mappedMock = mockAlumni.map(r => ({
        id: r.register_number || r.id,
        name: r.name,
        email: r.email || r.personal_email || '',
        registerNumber: r.register_number || '',
        role: 'alumni',
        department: r.department,
        graduationYear: r.graduation_year,
        avatar: '',
        bio: `Distinguished SRM graduate in ${r.department}.`,
        linkedIn: r.linkedin_url || '',
        company: r.company_name || 'Industry Leader',
        currentCompany: r.company_name || 'Industry Leader',
        designation: r.designation || 'Professional',
        location: 'Chennai, India',
        reputation: { score: 100, level: 'Expert', badges: ['Verified'] },
        profileCompleted: true,
        skills: r.skills ? r.skills.split(',').map((s: string) => s.trim()).filter(Boolean) : [],
        phone: r.phone_number,
        socialLinks: { github: '', linkedin: r.linkedin_url || '', portfolio: '' }
      }));
      return reply.send([...result, ...mappedMock]);
    }

    return reply.send(result);
  });

  // GET /api/users/:id - Get user by ID
  fastify.get('/api/users/:id', async (request, reply) => {
    const { id } = request.params as { id: string };

    if (supabase) {
      const { data, error } = await supabase
        .from('users')
        .select('*')
        .eq('register_number', id)
        .single();

      if (error || !data) {
        return reply.status(404).send({ error: 'User not found', code: 404 });
      }
      return reply.send(mapDbUserToAppUser(data));
    }

    return reply.status(404).send({ error: 'User not found', code: 404 });
  });

  // PUT /api/users/:id - Update user
  fastify.put('/api/users/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const updates = request.body as any;

    const dbUpdates = mapAppUserToDbUser(updates);
    delete dbUpdates.id;

    if (supabase) {
      const { data, error } = await supabase
        .from('users')
        .update(dbUpdates)
        .eq('register_number', id)
        .select()
        .single();

      if (error) {
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send(mapDbUserToAppUser(data));
    }

    return reply.send({ ...updates, id });
  });

  // GET /api/users/search - Search users
  fastify.get('/api/users/search', async (request, reply) => {
    const { q } = request.query as { q: string };

    if (supabase) {
      const { data, error } = await supabase
        .from('users')
        .select('*')
        .or(`name.ilike.%${q}%,email.ilike.%${q}%,department.ilike.%${q}%`)
        .limit(20);

      if (error) {
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send(data.map(mapDbUserToAppUser));
    }

    return reply.send([]);
  });
}
