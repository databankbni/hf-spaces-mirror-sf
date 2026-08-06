import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import { mockEvents } from '../data/mock.js';

export async function eventRoutes(fastify: FastifyInstance) {
  fastify.get('/api/events', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase.from('events').select('*');
      if (error) {
        if (isTableMissingError(error)) return reply.send(mockEvents);
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send(mockEvents);
      }
      return reply.send(data);
    }
    return reply.send(mockEvents);
  });

  fastify.get('/api/events/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { data: event, error } = await supabase.from('events').select('*').eq('id', id).single();
      if (!error && event) {
        return reply.send(event);
      }
    }
    const event = mockEvents.find((e) => e.id === id);
    if (!event) return reply.status(404).send({ error: 'Not found', code: 404 });
    return reply.send(event);
  });

  fastify.post('/api/events', { preHandler: authMiddleware }, async (request, reply) => {
    const data = request.body as any;
    const dbEvent = {
      id: crypto.randomUUID(),
      title: data.title,
      description: data.description,
      date: data.date,
      time: data.time,
      location: data.location || '',
      type: data.type,
      coverImage: data.banner || data.coverImage || '',
      attendees: [],
      createdBy: (request as any).user?.id || data.createdBy || '',
      createdByName: (request as any).user?.name || data.createdByName || '',
      createdAt: new Date().toISOString()
    };
    if (supabase) {
      const { data: inserted, error } = await supabase.from('events').insert(dbEvent).select().single();
      if (error) {
        if (isTableMissingError(error)) { mockEvents.unshift(dbEvent); return reply.status(201).send(dbEvent); }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(inserted);
    }
    mockEvents.unshift(dbEvent);
    return reply.status(201).send(dbEvent);
  });

  fastify.put('/api/events/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const updates = request.body as any;
    
    const dbUpdates: any = {};
    if (updates.title !== undefined) dbUpdates.title = updates.title;
    if (updates.description !== undefined) dbUpdates.description = updates.description;
    if (updates.date !== undefined) dbUpdates.date = updates.date;
    if (updates.time !== undefined) dbUpdates.time = updates.time;
    if (updates.location !== undefined) dbUpdates.location = updates.location;
    if (updates.type !== undefined) dbUpdates.type = updates.type;
    if (updates.banner !== undefined) dbUpdates.coverImage = updates.banner;
    if (updates.coverImage !== undefined) dbUpdates.coverImage = updates.coverImage;

    if (supabase) {
      const { data: updated, error } = await supabase
        .from('events')
        .update(dbUpdates)
        .eq('id', id)
        .select()
        .single();
      if (!error && updated) {
        return reply.send(updated);
      }
    }
    const index = mockEvents.findIndex((e) => e.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Not found', code: 404 });
    mockEvents[index] = { ...mockEvents[index], ...updates };
    return reply.send(mockEvents[index]);
  });

  fastify.delete('/api/events/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { error } = await supabase.from('events').delete().eq('id', id);
      if (!error) {
        return reply.send({ success: true });
      }
    }
    const index = mockEvents.findIndex((e) => e.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Not found', code: 404 });
    mockEvents.splice(index, 1);
    return reply.send({ success: true });
  });

  fastify.post('/api/events/:id/attend', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const { userId } = request.body as { userId: string };
    if (supabase) {
      const { data: event, error: fetchError } = await supabase.from('events').select('*').eq('id', id).single();
      if (!fetchError && event) {
        const attendeesList = event.attendees || [];
        if (!attendeesList.includes(userId)) {
          attendeesList.push(userId);
          const { data: updated, error: updateError } = await supabase
            .from('events')
            .update({ attendees: attendeesList })
            .eq('id', id)
            .select()
            .single();
          if (!updateError && updated) {
            return reply.send(updated);
          }
        } else {
          return reply.send(event);
        }
      }
    }
    const event = mockEvents.find((e) => e.id === id);
    if (!event) return reply.status(404).send({ error: 'Not found', code: 404 });
    if (!event.attendees.includes(userId)) event.attendees.push(userId);
    return reply.send(event);
  });
}
