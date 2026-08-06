-- Seed partner_logos table with initial company logos
INSERT INTO public.partner_logos (company_name, logo_url) VALUES
('Accenture', '/company-logos/01_accenture.png'),
('AIM India', '/company-logos/02_aim_india.png'),
('Bajaj Allianz Life', '/company-logos/03_bajaj_allianz_life.png'),
('Bank of America', '/company-logos/04_bank_of_america.png'),
('BankBazaar', '/company-logos/05_bankbazaar.png'),
('Capgemini', '/company-logos/06_capgemini.png'),
('CogNet', '/company-logos/07_cognet.png'),
('CogniZen Innovations', '/company-logos/08_cognizen_innovations.png'),
('Cyberbots', '/company-logos/09_cyberbots.png'),
('Delhivery', '/company-logos/10_delhivery.png'),
('Eduversity', '/company-logos/11_eduversity.png'),
('Firstsource', '/company-logos/12_firstsource.png'),
('HCL Technologies', '/company-logos/13_hcl_technologies.png'),
('Infynect', '/company-logos/14_infynect.png'),
('Intellect', '/company-logos/15_intellect.png'),
('Internzvalley', '/company-logos/16_internzvalley.png'),
('Intrainz Innovation', '/company-logos/17_intrainz_innovation_pvt_ltd.png'),
('Kitech', '/company-logos/18_kitech.png'),
('Knack Magazine', '/company-logos/19_knack_magazine.png'),
('Federal Bank', '/company-logos/20_federal_bank.png'),
('Lorman Kitchen Equipment', '/company-logos/21_lorman_kitchen_equipment.png'),
('LTIMindtree', '/company-logos/22_ltimindtree.png'),
('Maiyyam', '/company-logos/23_maiyyam.png'),
('Mastech Digital', '/company-logos/24_mastech_digital.png'),
('Micron', '/company-logos/25_micron.png'),
('Nokia', '/company-logos/26_nokia.png'),
('Objectways', '/company-logos/27_objectways.png'),
('Pronoi Insurance', '/company-logos/28_pronoi_insurance_marketing_pvt__ltd.png'),
('AstraZeneca', '/company-logos/29_astrazeneca.png'),
('Prodapt', '/company-logos/30_prodapt.png'),
('Pursuit Future Technologies', '/company-logos/31_pursuit_future_technologies.png'),
('QSpiders', '/company-logos/32_qspider.png'),
('Reliance Nippon Life', '/company-logos/33_reliance_nippon_life_insurance.png'),
('Shri Narayani', '/company-logos/34_shri_narayani.png'),
('SRM Prime Hospital', '/company-logos/35_srm_prime_hospital.png'),
('Sutherland', '/company-logos/36_sutherland.png'),
('TCS', '/company-logos/37_tata_consultancy_services__tcs.png'),
('Verizon', '/company-logos/38_verizon.png'),
('Zielhoch', '/company-logos/39_zielhoch.png');

-- Seed alumni_events table with initial events
INSERT INTO public.alumni_events (title, description, date, time, venue, brochure_url, created_by) VALUES
('Global Alumni Meet 2026', 'Welcome back to campus! Our annual alumni meet brings together graduates from all departments. Participate in networking sessions, department lobbying, project showcase, and a panel discussion on future tech trends.', 'Jul 24, 2026', '10:00 AM - 04:00 PM', 'Chennai Campus, Main Auditorium', 'https://images.unsplash.com/photo-1540575467063-178a50c2df87?auto=format&fit=crop&q=80&w=600', 'Admin'),
('Mentorship & Career Accelerator', 'Learn from alumni working at top tech firms (Google, Amazon, Microsoft, and Zoho). Get insights on preparation strategies, interview tips, portfolio reviews, and resume formatting to land top-tier opportunities.', 'Aug 08, 2026', '06:00 PM - 08:00 PM', 'Online Webinar (Vercel Room)', 'https://images.unsplash.com/photo-1515187029135-18ee286d815b?auto=format&fit=crop&q=80&w=600', 'Admin'),
('System Design Masterclass', 'Master system design fundamentals with interactive exercises. We will cover microservices architecture, load balancing, caching strategies, SQL vs NoSQL, and scalability bottlenecks using production-grade patterns.', 'Aug 22, 2026', '05:00 PM - 07:30 PM', 'Online Workshop (Vercel Room)', 'https://images.unsplash.com/photo-1531403009284-440f080d1e12?auto=format&fit=crop&q=80&w=600', 'Admin');

-- Seed alumni_spotlights table with initial spotlights
INSERT INTO public.alumni_spotlights (name, batch, department, designation, company_name, quote, image_url, location) VALUES
('Nithish Kumar', '2020-2022', 'MCA', 'Software Engineer', 'Optum', 'It was my immense luck and fortune to be part of SRM Ramapuram Campus, where I completed my MCA degree. I got placed with my dream company, Optum, Hyderabad, with a CTC of 14.2 LPA. The institution has the best and most helpful faculty and placement cell. The exposure here added a lot to my confidence.', 'https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?auto=format&fit=crop&q=80&w=150', 'Hyderabad'),
('Yashwanth Kumar', '2020-2022', 'MCA', 'Software Engineer', 'Philips', 'I completed my Master''s in Computer Applications at SRM Ramapuram Campus, where we received extensive placement training from the very beginning of our program. This preparation played a crucial role in helping us excel in interviews and secure great opportunities.', 'https://images.unsplash.com/photo-1570295999919-56ceb5ecca61?auto=format&fit=crop&q=80&w=150', 'Bangalore'),
('Sharath K', '2020-2022', 'MCA', 'Software Engineer', 'Philips', 'I feel immense pleasure to share that I completed my MCA degree at SRM Ramapuram Campus. I''m delighted to begin my professional journey as a Software Engineer at Philips with a CTC of 10 LPA. The faculty members guide and support us at every step of success and failure.', 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?auto=format&fit=crop&q=80&w=150', 'Bangalore'),
('T Saravanan', '2010-2013', 'MCA', 'Senior Test Associate', 'Elait Technologies', 'I have completed my master''s in Computer Applications at SRM, Ramapuram Campus. We got placement-related training from the day we joined college, which was the key reason we could crack interviews easily. I''m proud to say I got placed in a good company.', 'https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&q=80&w=150', 'Chennai');
