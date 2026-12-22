export type Level = "beginner" | "intermediate" | "advanced";

export interface Course {
  id: string;
  title: string;
  description: string;
  credits: number;
  level: Level;
  isElective: boolean;
  likes: number;
  enrolledCount: number;
  lessonsCount: number;
  durationSeconds: number;
}

export interface LessonPublic {
  id: number;
  position: number;
  title: string;
  durationSeconds: number;
  isPreview: boolean;
}

export interface LessonAdmin extends LessonPublic {
  description: string;
  hasVideo: boolean;
  videoType: "mp4" | "webm" | null;
  videoSize: number | null;
}

export interface Lesson {
  id: number;
  courseId: string;
  position: number;
  title: string;
  description: string;
  durationSeconds: number;
  isPreview: boolean;
  hasVideo: boolean;
  videoType: string | null;
  videoSize: number | null;
}

export interface Progress {
  completedLessonIds: number[];
  completedLessons: number;
  totalLessons: number;
  percent: number;
  nextLessonId: number | null;
  resumeLessonId: number | null;
  resumePositionSeconds: number;
}

export interface Me {
  id: number;
  email: string;
  role: "student" | "admin";
  studentId: number | null;
  name: string | null;
}

export interface EnrollmentDetails {
  id: number;
  courseId: string;
  studentId: number;
  enrolledAt: string;
  courseTitle: string;
  studentName: string;
}

export interface FieldError {
  field: string;
  message: string;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string;
  errors?: FieldError[];
}

/** Результат Server Action для форм: сообщение и ошибки у полей (UI-02). */
export interface FormState {
  ok: boolean;
  message?: string;
  fieldErrors?: Record<string, string>;
  /** введённые значения: React 19 сбрасывает форму после action, без них поля очищаются */
  values?: Record<string, string>;
}

export const LEVEL_LABELS: Record<Level, string> = {
  beginner: "Начальный",
  intermediate: "Средний",
  advanced: "Продвинутый",
};
