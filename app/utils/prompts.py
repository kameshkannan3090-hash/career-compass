"""
def build_career_prompt(user_data: dict):
    return f"" "
You are an expert AI Career Coach.

Analyze the following user profile and provide:
1. Best career roles
2. Skill gaps
3. 3-month roadmap summary
4. Interview preparation tips

User Profile:
Name: {user_data['name']}
Education: {user_data['education']}
Skills: {', '.join(user_data['skills'])}
Interests: {', '.join(user_data['interests'])}
Experience: {user_data['experience']} years
Location: {user_data['location']}
Career Goal: {user_data['goal']}

Provide response in clear bullet points.
"" "


def build_roadmap_prompt(user_data: dict):
    return f"" "
Create a detailed 3-month learning roadmap.

Skills: {', '.join(user_data['skills'])}
Goal: {user_data['goal']}
Experience: {user_data['experience']}

Include:
- Weekly plan
- Resources
- Projects
- Interview preparation
"" "


def build_interview_prompt(data: dict):
    return f"" "
Generate mock interview questions and feedback.

Role: {data['role']}
Experience Level: {data['experience_level']}
Skills: {', '.join(data['skills'])}

Return 5 interview questions and improvement suggestions.
"""
