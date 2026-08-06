import { FastifyInstance } from 'fastify';
import { authMiddleware } from '../middleware/auth.js';
import { supabase, isTableMissingError } from '../config/supabase.js';
import { mockPosts } from '../data/mock.js';

// Helper to map DB post to App Post structure (camelCase/snake_case compliance)
const mapDbPost = (p: any) => {
  if (!p) return p;
  
  // Compute counts from arrays if missing
  const likesArray = Array.isArray(p.likes) ? p.likes : [];
  const commentsArray = Array.isArray(p.comments) ? p.comments : [];
  const likesCount = p.likes_count !== undefined && p.likes_count !== null ? p.likes_count : likesArray.length;
  const commentsCount = p.comments_count !== undefined && p.comments_count !== null ? p.comments_count : commentsArray.length;

  return {
    ...p,
    imageUrl: p.image_url || p.imageUrl || null,
    image_url: p.image_url || p.imageUrl || null,
    authorId: p.user_id || p.authorId || '',
    user_id: p.user_id || p.authorId || '',
    createdAt: p.created_at || p.createdAt,
    created_at: p.created_at || p.createdAt,
    updatedAt: p.updated_at || p.updatedAt || p.created_at || p.createdAt,
    updated_at: p.updated_at || p.updatedAt || p.created_at || p.createdAt,
    likes_count: likesCount,
    comments_count: commentsCount,
    likes: likesArray,
    comments: commentsArray
  };
};

export async function postRoutes(fastify: FastifyInstance) {
  
  // ==========================================
  // NEW /posts ROUTE SPECIFICATIONS
  // ==========================================

  // 1. GET /posts - Returns all posts ordered by created_at DESC
  fastify.get('/posts', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase
        .from('posts')
        .select('*')
        .order('created_at', { ascending: false });

      if (error) {
        if (isTableMissingError(error)) return reply.send(mockPosts.map(mapDbPost));
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send((data || []).map(mapDbPost));
    }
    return reply.send(mockPosts.map(mapDbPost));
  });

  // 2. GET /posts/:id - Returns a single post with all details
  fastify.get('/posts/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { data, error } = await supabase
        .from('posts')
        .select('*')
        .eq('id', id)
        .single();

      if (error || !data) {
        return reply.status(404).send({ error: 'Post not found', code: 404 });
      }
      return reply.send(mapDbPost(data));
    }
    const post = mockPosts.find((p) => p.id === id);
    if (!post) return reply.status(404).send({ error: 'Post not found', code: 404 });
    return reply.send(mapDbPost(post));
  });

  // 3. POST /posts - Supports content text and image uploads
  fastify.post('/posts', { preHandler: authMiddleware }, async (request, reply) => {
    if (!request.isMultipart()) {
      return reply.status(400).send({ error: 'Request must be multipart/form-data', code: 400 });
    }

    try {
      const parts = request.parts();
      let content = '';
      let title = '';
      let category = 'Discussion';
      let communityId = '';
      
      let imageBuffer: Buffer | null = null;
      let imageFileName = '';
      let imageMimeType = '';

      for await (const part of parts) {
        if (part.type === 'file') {
          if (part.fieldname === 'image') {
            const buf = await part.toBuffer();
            if (buf.length > 5 * 1024 * 1024) {
              return reply.status(400).send({ error: 'Image size exceeds maximum limit of 5 MB', code: 400 });
            }
            const mime = part.mimetype;
            const allowedTypes = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
            if (!allowedTypes.includes(mime)) {
              return reply.status(400).send({ error: 'Invalid file format. Allowed formats: JPG, JPEG, PNG, WebP', code: 400 });
            }
            imageBuffer = buf;
            imageFileName = part.filename;
            imageMimeType = mime;
          }
        } else {
          const val = part.value as string;
          if (part.fieldname === 'content') content = val;
          else if (part.fieldname === 'title') title = val;
          else if (part.fieldname === 'category') category = val;
          else if (part.fieldname === 'communityId') communityId = val;
        }
      }

      if (!content.trim() && !imageBuffer) {
        return reply.status(400).send({ error: 'Post must contain at least text content or an image', code: 400 });
      }

      let image_url: string | null = null;

      // Handle image upload to Supabase Storage
      if (imageBuffer) {
        if (supabase) {
          const fileExt = imageFileName.split('.').pop() || 'png';
          const fileName = `${Math.random().toString(36).substring(2)}-${Date.now()}.${fileExt}`;
          const filePath = `uploads/${fileName}`;

          const { error: uploadError } = await supabase.storage
            .from('post-images')
            .upload(filePath, imageBuffer, {
              contentType: imageMimeType,
              upsert: false
            });

          if (uploadError) {
            return reply.status(500).send({ error: `Storage upload failed: ${uploadError.message}`, code: 500 });
          }

          const { data: publicUrlData } = supabase.storage
            .from('post-images')
            .getPublicUrl(filePath);

          image_url = publicUrlData.publicUrl;
        } else {
          // Local/mock fallback: encode buffer as data URI so it loads instantly in UI demo
          image_url = `data:${imageMimeType};base64,${imageBuffer.toString('base64')}`;
        }
      }

      const registerNumber = (request.user as any)?.id || 'ADMIN01';

      // Look up user details in the users table to fetch metadata
      let authorName = 'Anonymous User';
      let authorAvatar = '';
      let authorRole = 'student';

      if (supabase) {
        const { data: dbUser } = await supabase
          .from('users')
          .select('*')
          .eq('register_number', registerNumber)
          .single();
        if (dbUser) {
          authorName = dbUser.name;
          authorAvatar = dbUser.avatar || '';
          authorRole = dbUser.role || 'student';
        }
      }

      const postId = crypto.randomUUID();
      const newPost = {
        id: postId,
        user_id: registerNumber,
        content,
        image_url,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        likes_count: 0,
        comments_count: 0,

        // Backwards compatibility keys
        title: title || content.substring(0, 45) || 'Untitled Post',
        category: category || 'Discussion',
        "communityId": communityId || 'general',
        "imageUrl": image_url,
        "videoUrl": null,
        "authorId": registerNumber,
        "authorName": authorName,
        "authorAvatar": authorAvatar,
        "authorRole": authorRole,
        likes: [],
        comments: [],
        shares: 0,
        "createdAt": new Date().toISOString()
      };

      if (supabase) {
        const { data, error } = await supabase.from('posts').insert(newPost).select().single();
        if (error) {
          if (isTableMissingError(error)) {
            mockPosts.unshift(newPost);
            return reply.status(201).send(mapDbPost(newPost));
          }
          return reply.status(500).send({ error: error.message, code: 500 });
        }
        return reply.status(201).send(mapDbPost(data));
      }

      mockPosts.unshift(newPost);
      return reply.status(201).send(mapDbPost(newPost));
    } catch (err: any) {
      return reply.status(500).send({ error: err.message || 'Failed to parse multipart form', code: 500 });
    }
  });

  // ==========================================
  // COMPATIBILITY/LEGACY /api/posts ROUTES
  // ==========================================

  fastify.get('/api/posts', async (request, reply) => {
    if (supabase) {
      const { data, error } = await supabase
        .from('posts')
        .select('*')
        .order('createdAt', { ascending: false });

      if (error) {
        if (isTableMissingError(error)) return reply.send(mockPosts.map(mapDbPost));
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      if (!data || data.length === 0) {
        return reply.send(mockPosts.map(mapDbPost));
      }
      return reply.send(data.map(mapDbPost));
    }
    return reply.send(mockPosts.map(mapDbPost));
  });

  fastify.get('/api/posts/:id', async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { data, error } = await supabase.from('posts').select('*').eq('id', id).single();
      if (error || !data) return reply.status(404).send({ error: 'Post not found', code: 404 });
      return reply.send(mapDbPost(data));
    }
    const post = mockPosts.find((p) => p.id === id);
    if (!post) return reply.status(404).send({ error: 'Post not found', code: 404 });
    return reply.send(mapDbPost(post));
  });

  fastify.post('/api/posts', { preHandler: authMiddleware }, async (request, reply) => {
    const post = request.body as any;
    const { isSaved, ...dbPost } = post;
    const newPost = { id: crypto.randomUUID(), ...dbPost, likes: [], comments: [], createdAt: new Date().toISOString() };

    if (supabase) {
      const { data, error } = await supabase.from('posts').insert(newPost).select().single();
      if (error) {
        if (isTableMissingError(error)) { mockPosts.unshift(newPost); return reply.status(201).send(mapDbPost(newPost)); }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(mapDbPost(data));
    }
    mockPosts.unshift(newPost);
    return reply.status(201).send(mapDbPost(newPost));
  });

  fastify.put('/api/posts/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const updates = request.body as any;
    const { isSaved, ...dbUpdates } = updates;
    
    // Auto-update comments count if comments list changes
    if (dbUpdates.comments) {
      dbUpdates.comments_count = Array.isArray(dbUpdates.comments) ? dbUpdates.comments.length : 0;
    }

    if (supabase) {
      const { data, error } = await supabase.from('posts').update(dbUpdates).eq('id', id).select().single();
      if (error) {
        if (isTableMissingError(error)) {
          const index = mockPosts.findIndex((p) => p.id === id);
          if (index === -1) return reply.status(404).send({ error: 'Post not found', code: 404 });
          mockPosts[index] = { ...mockPosts[index], ...dbUpdates };
          return reply.send(mapDbPost(mockPosts[index]));
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send(mapDbPost(data));
    }
    const index = mockPosts.findIndex((p) => p.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Post not found', code: 404 });
    mockPosts[index] = { ...mockPosts[index], ...dbUpdates };
    return reply.send(mapDbPost(mockPosts[index]));
  });

  fastify.delete('/api/posts/:id', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    if (supabase) {
      const { error } = await supabase.from('posts').delete().eq('id', id);
      if (error) {
        if (isTableMissingError(error)) {
          const index = mockPosts.findIndex((p) => p.id === id);
          if (index === -1) return reply.status(404).send({ error: 'Post not found', code: 404 });
          mockPosts.splice(index, 1);
          return reply.send({ message: 'Post deleted' });
        }
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send({ message: 'Post deleted' });
    }
    const index = mockPosts.findIndex((p) => p.id === id);
    if (index === -1) return reply.status(404).send({ error: 'Post not found', code: 404 });
    mockPosts.splice(index, 1);
    return reply.send({ message: 'Post deleted' });
  });

  fastify.post('/api/posts/:id/like', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const { userId } = request.body as { userId: string };

    if (supabase) {
      try {
        const { data: post, error } = await supabase.from('posts').select('*').eq('id', id).single();
        if (error || !post) {
          if (isTableMissingError(error)) {
            // Fallback to mock
            const mPost = mockPosts.find((p) => p.id === id);
            if (!mPost) return reply.status(404).send({ error: 'Post not found', code: 404 });
            const likesList = Array.isArray(mPost.likes) ? mPost.likes : [];
            const likeIndex = likesList.indexOf(userId);
            if (likeIndex === -1) {
              mPost.likes = [...likesList, userId];
            } else {
              mPost.likes = likesList.filter((uid) => uid !== userId);
            }
            (mPost as any).likes_count = mPost.likes.length;
            return reply.send(mapDbPost(mPost));
          }
          return reply.status(404).send({ error: 'Post not found', code: 404 });
        }

        const likesList = Array.isArray(post.likes) ? post.likes : [];
        const likeIndex = likesList.indexOf(userId);
        const newLikes = [...likesList];
        if (likeIndex === -1) {
          newLikes.push(userId);
        } else {
          newLikes.splice(likeIndex, 1);
        }

        const { data: updatedPost, error: updateError } = await supabase
          .from('posts')
          .update({ 
            likes: newLikes,
            likes_count: newLikes.length
          })
          .eq('id', id)
          .select()
          .single();

        if (updateError) return reply.status(500).send({ error: updateError.message, code: 500 });
        return reply.send(mapDbPost(updatedPost));
      } catch (err: any) {
        console.error('Database connection failed, fallback to mock:', err);
      }
    }

    const post = mockPosts.find((p) => p.id === id);
    if (!post) return reply.status(404).send({ error: 'Post not found', code: 404 });
    const likesList = Array.isArray(post.likes) ? post.likes : [];
    const likeIndex = likesList.indexOf(userId);
    if (likeIndex === -1) {
      post.likes = [...likesList, userId];
    } else {
      post.likes = likesList.filter((uid) => uid !== userId);
    }
    (post as any).likes_count = post.likes.length;
    return reply.send(mapDbPost(post));
  });

  // 4. POST /api/posts/:id/report - Report a post for abusive content
  fastify.post('/api/posts/:id/report', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const { reason, details } = request.body as { reason: string; details?: string };
    const reporterId = (request.user as any).id;

    if (!reason) {
      return reply.status(400).send({ error: 'Reason is required to report a post', code: 400 });
    }

    if (supabase) {
      const { data, error } = await supabase
        .from('post_reports')
        .insert({
          post_id: id,
          reporter_id: reporterId,
          reason,
          details: details || ''
        })
        .select()
        .single();

      if (error) {
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.status(201).send(data);
    }

    const mockReport = {
      id: crypto.randomUUID(),
      post_id: id,
      reporter_id: reporterId,
      reason,
      details: details || '',
      created_at: new Date().toISOString()
    };
    return reply.status(201).send(mockReport);
  });

  // 5. GET /api/posts/reports - Get all reported posts (Admin only)
  fastify.get('/api/posts/reports', { preHandler: authMiddleware }, async (request, reply) => {
    const userRole = (request.user as any).role;
    if (userRole !== 'admin') {
      return reply.status(403).send({ error: 'Only administrators can view post reports', code: 403 });
    }

    if (supabase) {
      const { data, error } = await supabase
        .from('post_reports')
        .select(`
          id,
          post_id,
          reporter_id,
          reason,
          details,
          created_at,
          posts (
            id,
            title,
            content,
            "authorName"
          )
        `)
        .order('created_at', { ascending: false });

      if (error) {
        if (isTableMissingError(error)) return reply.send([]);
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send(data || []);
    }
    return reply.send([]);
  });

  // 6. POST /api/posts/reports/:id/resolve - Resolve/dismiss a post report
  fastify.post('/api/posts/reports/:id/resolve', { preHandler: authMiddleware }, async (request, reply) => {
    const { id } = request.params as { id: string };
    const userRole = (request.user as any).role;
    if (userRole !== 'admin') {
      return reply.status(403).send({ error: 'Only administrators can resolve reports', code: 403 });
    }

    if (supabase) {
      const { error } = await supabase
        .from('post_reports')
        .delete()
        .eq('id', id);

      if (error) {
        return reply.status(500).send({ error: error.message, code: 500 });
      }
      return reply.send({ message: 'Report resolved successfully' });
    }
    return reply.send({ message: 'Report resolved successfully' });
  });
}

