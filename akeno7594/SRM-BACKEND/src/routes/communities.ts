import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import { mockCommunities } from '../data/mock.js';

export async function communityRoutes(fastify: FastifyInstance) {
  fastify.get('/api/communities', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase.from('communities').select('*').order('createdAt', { ascending: false });
      if (error) {
        if (isTableMissingError(error)) return reply.send(mockCommunities);
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send(mockCommunities);
      }
      return reply.send(data);
    }
    return reply.send(mockCommunities);
  });

  fastify.get('/api/communities/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { data, error } = await supabase.from('communities').select('*').eq('id', id).single();
      if (error || !data) return reply.status(404).send({ error: 'Community not found', code: 404 });
      return reply.send(data);
    }
    const community = mockCommunities.find((c) => c.id === id);
    if (!community) return reply.status(404).send({ error: 'Community not found', code: 404 });
    return reply.send(community);
  });

  fastify.post('/api/communities', { preHandler: authMiddleware }, async (request, reply) => {
    const community = request.body as any;
    const newCommunity = { id: crypto.randomUUID(), ...community, members: [community.createdBy], createdAt: new Date().toISOString() };
    if (supabase) {
      const { data, error } = await supabase.from('communities').insert(newCommunity).select().single();
      if (error) {
        if (isTableMissingError(error)) { mockCommunities.unshift(newCommunity); return reply.status(201).send(newCommunity); }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(data);
    }
    mockCommunities.unshift(newCommunity);
    return reply.status(201).send(newCommunity);
  });

  fastify.post('/api/communities/:id/join', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const { userId } = request.body as { userId: string };

    if (supabase) {
      try {
        const { data: community, error: fetchError } = await supabase
          .from('communities')
          .select('*')
          .eq('id', id)
          .single();

        if (fetchError || !community) {
          if (isTableMissingError(fetchError)) {
            // Fallback to mock
            const c = mockCommunities.find((item) => item.id === id);
            if (!c) return reply.status(404).send({ error: 'Community not found', code: 404 });
            if (!c.members.includes(userId)) c.members.push(userId);
            return reply.send(c);
          }
          return reply.status(404).send({ error: 'Community not found', code: 404 });
        }

        const membersList = Array.isArray(community.members) ? community.members : [];
        if (!membersList.includes(userId)) {
          const newMembers = [...membersList, userId];
          const { data: updated, error: updateError } = await supabase
            .from('communities')
            .update({ 
              members: newMembers,
              memberCount: newMembers.length
            })
            .eq('id', id)
            .select()
            .single();
          if (updateError) return reply.status(500).send({ error: updateError.message, code: 500 });
          return reply.send(updated);
        }
        return reply.send(community);
      } catch (err: any) {
        console.error('Database connection failed, fallback to mock:', err);
      }
    }

    const community = mockCommunities.find((c) => c.id === id);
    if (!community) return reply.status(404).send({ error: 'Community not found', code: 404 });
    if (!community.members.includes(userId)) community.members.push(userId);
    return reply.send(community);
  });

  fastify.post('/api/communities/:id/leave', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const { userId } = request.body as { userId: string };

    if (supabase) {
      try {
        const { data: community, error: fetchError } = await supabase
          .from('communities')
          .select('*')
          .eq('id', id)
          .single();

        if (fetchError || !community) {
          if (isTableMissingError(fetchError)) {
            // Fallback to mock
            const c = mockCommunities.find((item) => item.id === id);
            if (!c) return reply.status(404).send({ error: 'Community not found', code: 404 });
            c.members = c.members.filter((m: any) => m !== userId);
            return reply.send(c);
          }
          return reply.status(404).send({ error: 'Community not found', code: 404 });
        }

        const membersList = Array.isArray(community.members) ? community.members : [];
        if (membersList.includes(userId)) {
          const newMembers = membersList.filter((m: any) => m !== userId);
          const { data: updated, error: updateError } = await supabase
            .from('communities')
            .update({ 
              members: newMembers,
              memberCount: newMembers.length
            })
            .eq('id', id)
            .select()
            .single();
          if (updateError) return reply.status(500).send({ error: updateError.message, code: 500 });
          return reply.send(updated);
        }
        return reply.send(community);
      } catch (err: any) {
        console.error('Database connection failed, fallback to mock:', err);
      }
    }

    const community = mockCommunities.find((c) => c.id === id);
    if (!community) return reply.status(404).send({ error: 'Community not found', code: 404 });
    community.members = community.members.filter((m: any) => m !== userId);
    return reply.send(community);
  });
}
