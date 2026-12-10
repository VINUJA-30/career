import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';

// Translations
const resources = {
  en: {
    translation: {
      "login_title": "Welcome to Career Connect",
      "login_subtitle": "AI-Based Interview Preparation System",
      "email_placeholder": "Email Address",
      "password_placeholder": "Password",
      "login_btn": "Login",
      "signup_btn": "Sign Up",
      "dashboard_title": "Your Dashboard",
      "upload_resume": "Upload Resume",
      "start_interview": "Start Interview",
      "dashboard_stats": "Performance Summary",
      "logout": "Logout",
      "language": "Language",
      "hr_interview": "HR Interview",
      "tech_interview": "Technical Interview",
      "coding_round": "Coding Round",
      "quiz_round": "Quiz Round"
    }
  },
  es: {
    translation: {
      "login_title": "Bienvenido a Career Connect",
      "login_subtitle": "Sistema de Preparación de Entrevistas Basado en IA",
      "email_placeholder": "Correo Electrónico",
      "password_placeholder": "Contraseña",
      "login_btn": "Iniciar Sesión",
      "signup_btn": "Registrarse",
      "dashboard_title": "Tu Panel",
      "upload_resume": "Subir Currículum",
      "start_interview": "Iniciar Entrevista",
      "dashboard_stats": "Resumen de Rendimiento",
      "logout": "Cerrar Sesión",
      "language": "Idioma",
      "hr_interview": "Entrevista de Recursos Humanos",
      "tech_interview": "Entrevista Técnica",
      "coding_round": "Ronda de Programación",
      "quiz_round": "Ronda de Cuestionario"
    }
  },
  fr: {
    translation: {
      "login_title": "Bienvenue sur Career Connect",
      "login_subtitle": "Système de Préparation aux Entretiens basé sur l'IA",
      "email_placeholder": "Adresse e-mail",
      "password_placeholder": "Mot de passe",
      "login_btn": "Se connecter",
      "signup_btn": "S'inscrire",
      "dashboard_title": "Votre Tableau de Bord",
      "upload_resume": "Télécharger le CV",
      "start_interview": "Commencer l'entretien",
      "dashboard_stats": "Résumé des Performances",
      "logout": "Se déconnecter",
      "language": "Langue",
      "hr_interview": "Entretien RH",
      "tech_interview": "Entretien Technique",
      "coding_round": "Épreuve de Codage",
      "quiz_round": "Épreuve de Quiz"
    }
  }
};

i18n
  .use(initReactI18next)
  .init({
    resources,
    lng: "en", // Default language
    fallbackLng: "en",
    interpolation: {
      escapeValue: false
    }
  });

export default i18n;
