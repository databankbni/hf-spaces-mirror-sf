// Mock data for development
// Replace with Supabase tables in production

export const mockPosts = [
  {
    id: '1',
    authorId: 'user1',
    authorName: 'John Doe',
    authorAvatar: '',
    authorRole: 'alumni',
    content: 'Excited to share that I just got promoted to Senior Software Engineer at Google! Thanks to all my mentors from SRM who guided me.',
    category: 'Achievement',
    likes: ['user2', 'user3'],
    comments: [
      {
        id: 'c1',
        authorId: 'user2',
        authorName: 'Jane Smith',
        authorAvatar: '',
        content: 'Congratulations! Well deserved!',
        createdAt: '2024-01-15T10:30:00Z',
      },
    ],
    createdAt: '2024-01-15T09:00:00Z',
  },
  {
    id: '2',
    authorId: 'user3',
    authorName: 'Priya Patel',
    authorAvatar: '',
    authorRole: 'student',
    content: 'Looking for internship opportunities in machine learning. Anyone from the AI/ML community can help?',
    category: 'Query',
    likes: ['user1'],
    comments: [],
    createdAt: '2024-01-14T14:20:00Z',
  },
];

export const mockCommunities = [
  {
    id: 'c1',
    name: 'Web Development',
    description: 'Explore HTML, CSS, JS, React, Node, and next-gen web frameworks.',
    category: 'Technology',
    coverImage: 'https://images.unsplash.com/photo-1547082299-de196ea013d6?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1547082299-de196ea013d6?auto=format&fit=crop&q=80&w=600',
    members: ['RA2532242020085', 'user1', 'user2', 'user3'],
    createdBy: 'user1',
    createdAt: '2024-01-01T00:00:00Z',
    rules: ['Be respectful', 'No spamming', 'Keep content related to web dev.'],
    postsCount: 15
  },
  {
    id: 'c2',
    name: 'Machine Learning',
    description: 'Discuss neural networks, computer vision, NLP, and model training.',
    category: 'Technology',
    coverImage: 'https://images.unsplash.com/photo-1527474305487-b87b222841cc?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1527474305487-b87b222841cc?auto=format&fit=crop&q=80&w=600',
    members: ['RA2532242020085', 'user2', 'user4'],
    createdBy: 'user2',
    createdAt: '2024-01-02T00:00:00Z',
    rules: ['Cite references for claims', 'Share research papers', 'No self-promotion.'],
    postsCount: 24
  },
  {
    id: 'c3',
    name: 'Cloud Computing',
    description: 'AWS, Azure, Google Cloud, Docker, Kubernetes, and serverless architectures.',
    category: 'Infrastructure',
    coverImage: 'https://images.unsplash.com/photo-1544197150-b99a580bb7a8?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1544197150-b99a580bb7a8?auto=format&fit=crop&q=80&w=600',
    members: ['user1', 'user3', 'user4'],
    createdBy: 'user3',
    createdAt: '2024-01-03T00:00:00Z',
    rules: ['Help others with cloud configs', 'Cost-optimization talks only'],
    postsCount: 8
  },
  {
    id: 'c4',
    name: 'Competitive Programming',
    description: 'Crack LeetCode, Codeforces, dynamic programming, and advanced data structures.',
    category: 'Algorithms',
    coverImage: 'https://images.unsplash.com/photo-1607799279861-4dd421887fb3?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1607799279861-4dd421887fb3?auto=format&fit=crop&q=80&w=600',
    members: ['RA2532242020085', 'user1', 'user2'],
    createdBy: 'user1',
    createdAt: '2024-01-04T00:00:00Z',
    rules: ['No direct solutions/spoilers without explanation', 'Use codeblocks'],
    postsCount: 31
  },
  {
    id: 'c5',
    name: 'UI/UX Design',
    description: 'Figma mockups, design systems, usability testing, and visual design principles.',
    category: 'Design',
    coverImage: 'https://images.unsplash.com/photo-1561070791-26c113006238?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1561070791-26c113006238?auto=format&fit=crop&q=80&w=600',
    members: ['user2', 'user3'],
    createdBy: 'user2',
    createdAt: '2024-01-05T00:00:00Z',
    rules: ['Provide constructive feedback', 'Share inspiration links'],
    postsCount: 19
  },
  {
    id: 'c6',
    name: 'Cybersecurity',
    description: 'Ethical hacking, cryptography, network defense, and CTF challenges.',
    category: 'Security',
    coverImage: 'https://images.unsplash.com/photo-1550751827-4bd374c3f58b?auto=format&fit=crop&q=80&w=600',
    banner: 'https://images.unsplash.com/photo-1550751827-4bd374c3f58b?auto=format&fit=crop&q=80&w=600',
    members: ['RA2532242020085', 'user4'],
    createdBy: 'user4',
    createdAt: '2024-01-06T00:00:00Z',
    rules: ['Absolutely no malicious activity/tutorials', 'Keep it educational'],
    postsCount: 12
  }
];

export const mockMentorshipRequests = [
  {
    id: 'm1',
    requesterId: 'user3',
    requesterName: 'Priya Patel',
    requesterAvatar: '',
    mentorId: 'user1',
    mentorName: 'John Doe',
    mentorAvatar: '',
    topic: 'Career Guidance',
    message: 'Hi John, I would love to get some guidance on building a career in tech.',
    status: 'pending',
    createdAt: '2024-01-10T08:00:00Z',
  },
];

export const mockOpportunities = [
  {
    id: 'o1',
    title: 'Frontend Developer Intern',
    company: 'Tech Corp',
    type: 'internship',
    description: 'Looking for a frontend developer intern with React experience',
    requirements: ['React', 'TypeScript', 'CSS'],
    salary: '₹25,000/month',
    location: 'Bangalore',
    postedBy: 'user1',
    postedByName: 'John Doe',
    approved: true,
    createdAt: '2024-01-12T10:00:00Z',
  },
];

export const mockEvents = [
  {
    id: 'e1',
    title: 'Annual Alumni Meetup',
    description: 'Join us for the annual alumni meetup at SRM campus',
    date: '2024-03-15',
    time: '10:00 AM',
    location: 'SRM Main Auditorium',
    type: 'offline',
    coverImage: '',
    attendees: ['user1', 'user2'],
    createdBy: 'user1',
    createdByName: 'John Doe',
    createdAt: '2024-01-05T00:00:00Z',
  },
];

export const mockMessages = [
  {
    id: 'msg1',
    senderId: 'user1',
    receiverId: 'user3',
    content: 'Hi! I saw your post about ML internships. Let me know if you need any help.',
    read: true,
    createdAt: '2024-01-14T15:00:00Z',
  },
];

export const mockChatThreads = [
  {
    id: 'thread1',
    participants: ['user1', 'user3'],
    lastMessage: mockMessages[0],
    messages: [],
    unreadCount: 0,
    createdAt: '2024-01-14T15:00:00Z',
  },
];
