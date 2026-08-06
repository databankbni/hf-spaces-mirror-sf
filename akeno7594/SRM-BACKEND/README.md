---
title: SRM Backend
emoji: 🚀
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# SRM Portal Backend

Node.js + Fastify backend API server for SRM Connect.

## Setup

```bash
# Install dependencies
npm install

# Copy environment variables
cp .env.example .env

# Edit .env with your Supabase credentials

# Start development server
npm run dev
```

## API Endpoints

### Authentication
- `POST /auth/register` - Register new user
- `POST /auth/login` - Login with email/password
- `POST /auth/otp/send` - Send OTP to email
- `POST /auth/otp/verify` - Verify OTP code
- `POST /auth/refresh` - Refresh JWT token

### Users
- `GET /api/users` - List all users
- `GET /api/users/:id` - Get user by ID
- `PUT /api/users/:id` - Update user
- `GET /api/users/search?q=` - Search users

### Posts
- `GET /api/posts` - List all posts
- `GET /api/posts/:id` - Get post by ID
- `POST /api/posts` - Create post
- `PUT /api/posts/:id` - Update post
- `DELETE /api/posts/:id` - Delete post
- `POST /api/posts/:id/like` - Toggle like

### Communities
- `GET /api/communities` - List all communities
- `GET /api/communities/:id` - Get community by ID
- `POST /api/communities` - Create community
- `POST /api/communities/:id/join` - Join community
- `POST /api/communities/:id/leave` - Leave community

### Mentorship
- `GET /api/mentorship` - List all requests
- `POST /api/mentorship` - Create request
- `PUT /api/mentorship/:id` - Update request status

### Opportunities
- `GET /api/opportunities` - List all opportunities
- `POST /api/opportunities` - Create opportunity
- `PUT /api/opportunities/:id` - Update opportunity
- `DELETE /api/opportunities/:id` - Delete opportunity

### Events
- `GET /api/events` - List all events
- `POST /api/events` - Create event
- `PUT /api/events/:id` - Update event
- `POST /api/events/:id/attend` - Attend event

### Messages
- `GET /api/messages` - Get user messages
- `GET /api/messages/threads` - Get chat threads
- `POST /api/messages` - Send message
- `PUT /api/messages/:id/read` - Mark as read

## Environment Variables

```env
PORT=3001
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
JWT_SECRET=your-jwt-secret
OTP_EXPIRY=300
```

## Development

The server runs on port 3001 by default. CORS is configured to allow requests from `http://localhost:5173` (frontend).
