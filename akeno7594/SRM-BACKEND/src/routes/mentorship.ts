import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import { mockMentorshipRequests } from '../data/mock.js';

export async function mentorshipRoutes(fastify: FastifyInstance) {
  fastify.get('/api/mentorship', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase.from('mentorship_requests').select('*');
      if (error) {
        if (isTableMissingError(error)) return reply.send(mockMentorshipRequests);
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send(mockMentorshipRequests);
      }
      return reply.send(data);
    }
    return reply.send(mockMentorshipRequests);
  });

  fastify.get('/api/mentorship/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    const req_ = mockMentorshipRequests.find((r) => r.id === id);
    if (!req_) return reply.status(404).send({ error: 'Not found', code: 404 });
    return reply.send(req_);
  });

  fastify.post('/api/mentorship', { preHandler: authMiddleware }, async (request, reply) => {
    const data = request.body as any;
    const newReq = { id: crypto.randomUUID(), ...data, status: 'pending' as const, createdAt: new Date().toISOString() };
    if (supabase) {
      const { data: inserted, error } = await supabase.from('mentorship_requests').insert(newReq).select().single();
      if (error) {
        if (isTableMissingError(error)) { mockMentorshipRequests.unshift(newReq); return reply.status(201).send(newReq); }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(inserted);
    }
    mockMentorshipRequests.unshift(newReq);
    return reply.status(201).send(newReq);
  });

  fastify.put('/api/mentorship/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const updates = request.body as any;
    const index = mockMentorshipRequests.findIndex((r) => r.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Not found', code: 404 });
    mockMentorshipRequests[index] = { ...mockMentorshipRequests[index], ...updates };
    return reply.send(mockMentorshipRequests[index]);
  });
}
