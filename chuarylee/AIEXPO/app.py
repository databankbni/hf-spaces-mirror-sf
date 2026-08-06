import gradio as gr
import random

# 20 Pre-defined career paths for IE with diverse specializations
ie_careers = [
    # Manufacturing & Production
    "You will become a Chief Automation Officer, leading the digital transformation of global manufacturing networks. Your expertise in process optimization will be sought after by Fortune 500 companies, and by 2030, you'll be recognized as a pioneer in Industry 5.0, where human creativity meets machine precision.",
    
    "The stars reveal that you will design the world's first fully autonomous zero-waste manufacturing facility. By 2030, your innovations in closed-loop production systems will eliminate industrial waste completely, setting a new global standard for sustainable manufacturing.",
    
    "Destiny points to you as the mastermind behind the 'Factory of the Future.' Your integration of digital twins, IoT sensors, and predictive maintenance will create production systems that self-optimize, reducing downtime by 80% and revolutionizing how we make everything.",
    
    # Supply Chain & Logistics
    "The stars reveal that you will architect the world's most resilient global supply chain network. By 2030, your blockchain-integrated logistics solutions will provide unprecedented transparency and trust, making supply chain disruptions a thing of the past.",
    
    "You are destined to pioneer AI-driven predictive logistics that anticipate demand before it exists. By 2030, your systems will route goods with quantum-level efficiency, reducing transportation costs by 50% while eliminating food waste in global distribution.",
    
    "The universe shows you revolutionizing last-mile delivery through drone swarm technology. By 2030, your optimization algorithms will coordinate thousands of autonomous vehicles, making same-day delivery accessible to even the most remote communities.",
    
    # Healthcare Systems
    "The cards reveal your calling in healthcare systems engineering. By 2030, you will design intelligent hospital networks that predict patient inflow, optimize resource allocation, and reduce wait times by 70%, saving countless lives through efficiency.",
    
    "Destiny reveals you as the architect of global pandemic response systems. Your modeling and optimization skills will create early warning networks that anticipate disease spread, enabling rapid, coordinated responses that protect millions of people worldwide.",
    
    # Sustainability & Green Engineering
    "You are chosen to lead the green industrial revolution. By 2030, your energy optimization systems will help factories achieve carbon neutrality while increasing productivity, proving that sustainability and profitability can coexist harmoniously.",
    
    "The stars foretell your breakthrough in circular economy design. You will create systems that transform industrial waste into valuable resources, closing the loop on production and creating a new paradigm of regenerative manufacturing.",
    
    # Smart Cities & Infrastructure
    "Your destiny lies in creating intelligent urban systems. By 2030, you will design smart city infrastructure that optimizes traffic flow, energy distribution, and public services in real-time, making cities more livable, sustainable, and connected.",
    
    "The universe reveals you as the visionary behind autonomous public transit networks. Your optimization algorithms will coordinate fleets of self-driving vehicles, reducing urban congestion by 60% and making public transportation the preferred choice for millions.",
    
    # Human Factors & Ergonomics
    "The cards show you championing human-centered industrial design. By 2030, your work will create workplaces where humans and machines collaborate safely and productively, reducing workplace injuries by 90% while maximizing human potential.",
    
    "You will become the leading voice in cognitive ergonomics, designing systems that enhance human decision-making rather than replace it. By 2030, your human-AI interaction models will set the standard for how people work alongside intelligent machines.",
    
    # Data Science & AI in IE
    "Destiny calls you to become the data prophet of industry. By 2030, your machine learning models will predict equipment failures before they occur, enabling truly predictive maintenance that saves industries billions while preventing catastrophic failures.",
    
    "The stars reveal your mastery of industrial AI. You will develop algorithms that optimize complex systems from microchips to megacities, your name becoming synonymous with algorithmic efficiency and intelligent system design.",
    
    # Operations Research & Optimization
    "You are destined to solve problems that seem impossible. By 2030, your optimization models will tackle global challenges—from food distribution to disaster relief—creating solutions that balance efficiency, equity, and sustainability.",
    
    "The universe shows you revolutionizing how organizations make decisions. Your operations research frameworks will help businesses and governments navigate complexity, making optimal choices that benefit all stakeholders.",
    
    # Emerging Technologies
    "The cards foretell your pioneering work in quantum industrial engineering. By 2030, you will apply quantum computing to solve optimization problems that would take classical computers millennia, unlocking new possibilities in logistics, finance, and manufacturing.",
    
    "You will lead the integration of AR/VR in industrial training. By 2030, your immersive learning systems will train the next generation of workers, reducing training time by 70% while increasing retention and reducing workplace accidents.",
    
    # Entrepreneurship & Innovation
    "The stars reveal your entrepreneurial spirit. By 2030, you will have founded a company that revolutionizes industrial automation, your innovations making advanced AI accessible to small manufacturers, democratizing the future of production."
]

# 10 Generalized career paths for non-IE
general_careers = [
    "Your unique talents will lead you to unexpected opportunities. By 2030, you will find yourself at the intersection of creativity and innovation, where your passion becomes your profession. The stars see great potential in your adaptability and willingness to grow.",
    
    "The universe whispers that your journey will be extraordinary. By 2030, you will have explored multiple paths, each teaching you valuable lessons. Your versatility will become your superpower, opening doors you never imagined possible.",
    
    "Destiny has a surprising path for you. By 2030, your curiosity and determination will lead you to discoveries that change not only your life but also the lives of those around you. Embrace the unknown—it holds your greatest adventures.",
    
    "Your future shines with possibility. By 2030, you will have developed skills that make you invaluable in any field. The stars suggest that your greatest contributions will come from combining your passions with emerging technologies.",
    
    "The cards reveal that your impact on the world will be significant. By 2030, your unique perspective and innovative thinking will create solutions to problems that haven't yet been imagined. Trust in your ability to adapt and thrive.",
    
    "The universe sees you becoming a bridge between disciplines. By 2030, your ability to connect different fields of knowledge will make you an invaluable collaborator, creating breakthrough innovations at the intersections of industries.",
    
    "Destiny whispers of unexpected leadership. By 2030, people will naturally gravitate toward your vision and integrity. Your journey will inspire others to pursue their own dreams, creating a ripple effect of positive change.",
    
    "The stars align for your creative breakthrough. By 2030, your innovative ideas will find their moment, and your name will become synonymous with fresh perspectives and bold solutions to modern challenges.",
    
    "You are destined to become a lifelong learner and teacher. By 2030, your knowledge and experience will guide the next generation, your legacy being not just what you achieved, but who you helped along the way.",
    
    "The cards show you thriving in a role you haven't yet imagined. By 2030, the convergence of technology and human insight will create entirely new professions, and you will be among the first to master them."
]

def tarot_prediction(major):
    major = major.lower().strip()
    
    # Expanded detection for all variations of IE
    ie_keywords = [
        "industrial engineering",
        "industrial engineer",
        "ie",
        "industrial",
        "ie major",
        "industrial engineer major",
        "industrial engineering major"
    ]
    
    # Check if any IE keyword is in the input
    is_ie = any(keyword in major for keyword in ie_keywords)
    
    if is_ie:
        career = random.choice(ie_careers)
        return (
            f"🔮 The cards reveal that you are a true child of industry and innovation! {career} "
            "✨ Your fate is written in the stars of tomorrow — carry this vision with you as you step into 2030."
        )
    else:
        # For non-IE, make it generalized and less specific
        career = random.choice(general_careers)
        return (
            f"🔮 The stars see you exploring diverse paths with **{major.title()}** at your side. {career} "
            "✨ Your journey is yours to shape — embrace every opportunity that comes your way."
        )

demo = gr.Interface(
    fn=tarot_prediction,
    inputs=gr.Textbox(
        label="🔮 Tell me your major",
        placeholder="Type your major here for a special prediction)..."
    ),
    outputs=gr.Textbox(
        label="✨ Your Career Prophecy",
        lines=14
    ),
    title="🔮 AI Tarot Reader",
    description="✨ Welcome, seeker of destiny. Tell me your major, and I shall reveal your career path in 2030"
)

demo.launch()