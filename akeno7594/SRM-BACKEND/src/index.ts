import "dotenv/config";
import Fastify from "fastify";
import cors from "@fastify/cors";
import jwt from "@fastify/jwt";
import multipart from "@fastify/multipart";

import { authRoutes } from "./routes/auth.js";
import { userRoutes } from "./routes/users.js";
import { postRoutes } from "./routes/posts.js";
import { communityRoutes } from "./routes/communities.js";
import { mentorshipRoutes } from "./routes/mentorship.js";
import { opportunityRoutes } from "./routes/opportunities.js";
import { eventRoutes } from "./routes/events.js";
import { messageRoutes } from "./routes/messages.js";
import { companyRoutes } from "./routes/companies.js";

const fastify = Fastify({
  logger: true,
  bodyLimit: 52428800, // 50MB limit to handle larger image uploads / base64 payloads
});

// Register plugins
await fastify.register(cors, {
  origin: process.env.CORS_ORIGIN?.split(",") || [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://vishal-srm-connect.vercel.app",
  ],
  credentials: true,
  allowedHeaders: [
    "Origin",
    "X-Requested-With",
    "Content-Type",
    "Accept",
    "Authorization",
    "X-Sandbox-Role",
  ],
  methods: ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
});

await fastify.register(multipart, {
  limits: {
    fileSize: 5 * 1024 * 1024 // 5 MB max image size
  }
});

await fastify.register(jwt, {
  secret: process.env.JWT_SECRET || "dev-secret-change-in-production",
});

// Health check
fastify.get("/health", async () => {
  return { status: "ok", timestamp: new Date().toISOString() };
});

// Register routes
await fastify.register(authRoutes);
await fastify.register(userRoutes);
await fastify.register(postRoutes);
await fastify.register(communityRoutes);
await fastify.register(mentorshipRoutes);
await fastify.register(opportunityRoutes);
await fastify.register(eventRoutes);
await fastify.register(messageRoutes);
await fastify.register(companyRoutes);

// Start server
const start = async () => {
  try {
    const port = parseInt(process.env.PORT || "3001");
    const host = process.env.HOST || "0.0.0.0";

    await fastify.listen({ port, host });
    console.log(`🚀 Server running at http://${host}:${port}`);
    console.log(`📝 API docs available at http://${host}:${port}/docs`);
  } catch (err) {
    fastify.log.error(err);
    process.exit(1);
  }
};

start();

// hi
