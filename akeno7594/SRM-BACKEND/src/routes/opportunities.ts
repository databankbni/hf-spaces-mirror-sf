import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import { mockOpportunities } from '../data/mock.js';

function mapDbToOpp(db: any) {
  return {
    id: db.id,
    company: db.company,
    role: db.role || db.title || '',
    type: db.type, // 'Job' or 'Internship'
    location: db.location || 'Remote',
    salary: db.salary || 'Competitive',
    skills: db.skills || db.requirements || [],
    description: db.description || '',
    applicantsCount: db.applicants_count || 0,
    approved: db.approved ?? true,
    status: db.status || 'Published',
    linkToApply: db.link_to_apply || '',
    publisherId: db.publisher_id || 'admin',
    publisherName: db.publisher_name || 'Admin',
    createdAt: db.created_at || new Date().toISOString()
  };
}

export async function opportunityRoutes(fastify: FastifyInstance) {
  // GET all opportunities
  fastify.get('/api/opportunities', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase.from('opportunities').select('*');
      if (error) {
        if (isTableMissingError(error)) {
          return reply.send(mockOpportunities);
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send([]);
      }
      const mapped = data.map(mapDbToOpp);
      return reply.send(mapped);
    }
    return reply.send(mockOpportunities);
  });

  // GET single opportunity
  fastify.get('/api/opportunities/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { data, error } = await supabase.from('opportunities').select('*').eq('id', id).single();
      if (!error && data) {
        return reply.send(mapDbToOpp(data));
      }
    }
    const opp = mockOpportunities.find((o) => o.id === id);
    if (!opp) return reply.status(404).send({ error: 'Not found', code: 404 });
    return reply.send(opp);
  });

  // POST new opportunity
  fastify.post('/api/opportunities', { preHandler: authMiddleware }, async (request, reply) => {
    const data = request.body as any;
    const dbPayload = {
      id: crypto.randomUUID(),
      company: data.company,
      role: data.role || data.title || '',
      type: data.type || 'Job',
      location: data.location || 'Remote',
      salary: data.salary || 'Competitive',
      skills: data.skills || data.requirements || [],
      description: data.description || '',
      applicants_count: 0,
      approved: data.approved ?? true,
      status: data.status || 'Published',
      link_to_apply: data.linkToApply || data.link_to_apply || 'https://srmist.edu.in',
      publisher_id: data.publisherId || 'admin',
      publisher_name: data.publisherName || 'Admin',
      created_at: new Date().toISOString()
    };

    if (supabase) {
      const { data: inserted, error } = await supabase
        .from('opportunities')
        .insert(dbPayload)
        .select()
        .single();
      
      if (error) {
        if (isTableMissingError(error)) {
          const fallbackOpp = mapDbToOpp(dbPayload);
          mockOpportunities.unshift(fallbackOpp as any);
          return reply.status(201).send(fallbackOpp);
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(mapDbToOpp(inserted));
    }

    const fallbackOpp = mapDbToOpp(dbPayload);
    mockOpportunities.unshift(fallbackOpp as any);
    return reply.status(201).send(fallbackOpp);
  });

  // PUT update opportunity
  fastify.put('/api/opportunities/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const updates = request.body as any;

    const dbUpdates: any = {};
    if (updates.company !== undefined) dbUpdates.company = updates.company;
    if (updates.role !== undefined) dbUpdates.role = updates.role;
    if (updates.type !== undefined) dbUpdates.type = updates.type;
    if (updates.location !== undefined) dbUpdates.location = updates.location;
    if (updates.salary !== undefined) dbUpdates.salary = updates.salary;
    if (updates.skills !== undefined) dbUpdates.skills = updates.skills;
    if (updates.description !== undefined) dbUpdates.description = updates.description;
    if (updates.approved !== undefined) dbUpdates.approved = updates.approved;
    if (updates.status !== undefined) dbUpdates.status = updates.status;
    if (updates.rejectionReason !== undefined) dbUpdates.rejection_reason = updates.rejectionReason;
    if (updates.applicantsCount !== undefined) dbUpdates.applicants_count = updates.applicantsCount;
    if (updates.applicants_count !== undefined) dbUpdates.applicants_count = updates.applicants_count;

    if (supabase) {
      // If there are no database fields to update (e.g. only frontend states), return the current object from DB
      if (Object.keys(dbUpdates).length === 0) {
        const { data: current, error } = await supabase.from('opportunities').select('*').eq('id', id).single();
        if (!error && current) {
          return reply.send(mapDbToOpp(current));
        }
      } else {
        const { data: updated, error } = await supabase
          .from('opportunities')
          .update(dbUpdates)
          .eq('id', id)
          .select()
          .single();
        
        if (!error && updated) {
          return reply.send(mapDbToOpp(updated));
        }
      }
    }

    const index = mockOpportunities.findIndex((o) => o.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Not found', code: 404 });
    mockOpportunities[index] = { ...mockOpportunities[index], ...updates };
    return reply.send(mockOpportunities[index]);
  });

  // DELETE opportunity
  fastify.delete('/api/opportunities/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };

    if (supabase) {
      const { error } = await supabase.from('opportunities').delete().eq('id', id);
      if (error && !isTableMissingError(error)) {
        return reply.status(500).send({ error: error.message, code: 500 });
      }
    }

    const index = mockOpportunities.findIndex((o) => o.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Not found', code: 404 });
    mockOpportunities.splice(index, 1);
    return reply.send({ message: 'Deleted' });
  });
}
