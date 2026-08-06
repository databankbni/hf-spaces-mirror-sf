export type UserRole = 'student' | 'alumni' | 'faculty' | 'admin';

export interface Reputation {
  score: number;
  level: string;
  badges: string[];
}

export interface User {
  id: string;
  name: string;
  email: string;
  registerNumber: string;
  role: UserRole;
  department: string;
  graduationYear: number;
  avatar: string;
  bio: string;
  linkedIn: string;
  company: string;
  designation: string;
  location: string;
  reputation: Reputation;
  profileCompleted: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface Post {
  id: string;
  authorId: string;
  authorName: string;
  authorAvatar: string;
  authorRole: UserRole;
  content: string;
  category: string;
  likes: string[];
  comments: Comment[];
  createdAt: string;
}

export interface Comment {
  id: string;
  authorId: string;
  authorName: string;
  authorAvatar: string;
  content: string;
  createdAt: string;
  replies?: Comment[];
}

export interface Community {
  id: string;
  name: string;
  description: string;
  category: string;
  coverImage: string;
  members: string[];
  createdBy: string;
  createdAt: string;
}

export interface MentorshipRequest {
  id: string;
  requesterId: string;
  requesterName: string;
  requesterAvatar: string;
  mentorId: string;
  mentorName: string;
  mentorAvatar: string;
  topic: string;
  message: string;
  status: 'pending' | 'accepted' | 'rejected' | 'completed';
  createdAt: string;
}

export interface Opportunity {
  id: string;
  title: string;
  company: string;
  type: 'internship' | 'full-time' | 'part-time' | 'freelance';
  description: string;
  requirements: string[];
  salary: string;
  location: string;
  postedBy: string;
  postedByName: string;
  approved: boolean;
  createdAt: string;
}

export interface Event {
  id: string;
  title: string;
  description: string;
  date: string;
  time: string;
  location: string;
  type: 'online' | 'offline' | 'hybrid';
  coverImage: string;
  attendees: string[];
  createdBy: string;
  createdByName: string;
  createdAt: string;
}

export interface Message {
  id: string;
  senderId: string;
  receiverId: string;
  content: string;
  read: boolean;
  createdAt: string;
}

export interface ChatThread {
  id: string;
  participants: string[];
  lastMessage: Message;
  unreadCount: number;
  createdAt: string;
}

export interface AuditLog {
  id: string;
  userId: string;
  action: string;
  details: string;
  createdAt: string;
}

export interface MapHub {
  id: string;
  name: string;
  location: string;
  coordinates: { lat: number; lng: number };
  members: string[];
}

export interface AlumniEvent {
  id: string;
  title: string;
  date: string;
  location: string;
  attendees: number;
}
