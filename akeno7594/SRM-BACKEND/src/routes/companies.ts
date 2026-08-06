import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import crypto from 'crypto';

import * as fs from 'fs';
import * as path from 'path';

let mockCompanies: any[] = [];
try {
  const mappingPath = path.resolve(process.cwd(), '../frontend/public/company-logos/mapping.json');
  mockCompanies = JSON.parse(fs.readFileSync(mappingPath, 'utf-8'));
} catch (err) {
  console.warn('Failed to load mapping.json for mockCompanies:', err);
}

export async function companyRoutes(fastify: FastifyInstance) {
  // GET /api/companies - Retrieve list of companies (routed to partner_logos)
  fastify.get('/api/companies', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase
        .from('partner_logos')
        .select('*')
        .order('company_name', { ascending: true });

      if (error) {
        if (isTableMissingError(error)) return reply.send(mockCompanies);
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send(mockCompanies);
      }
      // Map database partner_logos schema to company app schema
      const mapped = data.map(d => ({
        id: d.id,
        name: d.company_name,
        logo: d.logo_url
      }));
      return reply.send(mapped);
    }
    return reply.send(mockCompanies);
  });

  // POST /api/companies - Add a new company partner (routed to partner_logos)
  fastify.post('/api/companies', { preHandler: authMiddleware }, async (request, reply) => {
    const user = request.user as any;
    if (user.role !== 'admin') {
      return reply.status(403).send({ error: 'Forbidden: Admins only', code: 403 });
    }

    const { name, logo } = request.body as { name: string; logo: string };
    if (!name || !logo) {
      return reply.status(400).send({ error: 'Missing name or logo', code: 400 });
    }

    if (supabase) {
      const { data, error } = await supabase
        .from('partner_logos')
        .insert({
          company_name: name,
          logo_url: logo
        })
        .select()
        .single();

      if (error) {
        if (isTableMissingError(error)) {
          const newCompany = { id: crypto.randomUUID(), name, logo };
          mockCompanies.push(newCompany);
          return reply.status(201).send(newCompany);
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      
      const mapped = {
        id: data.id,
        name: data.company_name,
        logo: data.logo_url
      };
      return reply.status(201).send(mapped);
    }

    const newCompany = { id: crypto.randomUUID(), name, logo };
    mockCompanies.push(newCompany);
    return reply.status(201).send(newCompany);
  });

  // DELETE /api/companies/:id - Delete a company partner (routed to partner_logos)
  fastify.delete('/api/companies/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const user = request.user as any;
    if (user.role !== 'admin') {
      return reply.status(403).send({ error: 'Forbidden: Admins only', code: 403 });
    }

    const { id } = request.params as { id: string };

    if (supabase) {
      const { error } = await supabase
        .from('partner_logos')
        .delete()
        .eq('id', id);

      if (error) {
        if (isTableMissingError(error)) {
          mockCompanies = mockCompanies.filter(c => c.id !== id);
          return reply.status(204).send();
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(204).send();
    }

    mockCompanies = mockCompanies.filter(c => c.id !== id);
    return reply.status(204).send();
  });
}
