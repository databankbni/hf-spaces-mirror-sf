import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase } from '../config/supabase.js';
import { mockMessages, mockChatThreads } from '../data/mock.js';

export async function messageRoutes(fastify: FastifyInstance) {
  fastify.get('/api/messages', { preHandler: authMiddleware }, async (request, reply) => {
    const { userId } = request.query as { userId: string };
    const userMessages = mockMessages.filter(
      (m) => m.senderId === userId || m.receiverId === userId
    );
    return reply.send(userMessages);
  });

  fastify.get('/api/messages/threads', { preHandler: authMiddleware }, async (request, reply) => {
    const { userId } = request.query as { userId: string };
    const threads = mockChatThreads.filter((t) => t.participants.includes(userId));
    return reply.send(threads);
  });

  fastify.post('/api/messages', { preHandler: authMiddleware }, async (request, reply) => {
    const data = request.body as any;
    const newMessage = { id: crypto.randomUUID(), ...data, read: false, createdAt: new Date().toISOString() };
    mockMessages.push(newMessage);
    return reply.status(201).send(newMessage);
  });

  fastify.put('/api/messages/:id/read', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const message = mockMessages.find((m) => m.id === id);
    if (!message) return reply.status(404).send({ error: 'Not found', code: 404 });
    message.read = true;
    return reply.send(message);
  });
}
