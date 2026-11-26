import { lazy, Suspense, type ReactNode } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";
import { GuestOnly, RequireAuth } from "./components/RequireAuth";
import { Loading } from "./components/ui";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import { PreferencesProvider } from "./contexts/PreferencesContext";
import { ToastProvider } from "./contexts/ToastContext";
import AppLayout from "./layouts/AppLayout";

const Login = lazy(() => import("./pages/auth/Login"));
const Register = lazy(() => import("./pages/auth/Register"));
const ForgotPassword = lazy(() => import("./pages/auth/ForgotPassword"));
const ResetPassword = lazy(() => import("./pages/auth/ResetPassword"));
const StudentDashboard = lazy(() => import("./dashboards/StudentDashboard"));
const CreatorDashboard = lazy(() => import("./dashboards/CreatorDashboard"));
const AdminDashboard = lazy(() => import("./dashboards/AdminDashboard"));
const BrowseQuizzes = lazy(() => import("./pages/student/BrowseQuizzes"));
const QuizDetail = lazy(() => import("./pages/student/QuizDetail"));
const Attempts = lazy(() => import("./pages/student/Attempts"));
const Results = lazy(() => import("./pages/student/Results"));
const Achievements = lazy(() => import("./pages/student/Achievements"));
const Assigned = lazy(() => import("./pages/student/Assigned"));
const SoloPlay = lazy(() => import("./pages/play/SoloPlay"));
const AttemptResult = lazy(() => import("./pages/play/AttemptResult"));
const MultiplayerHome = lazy(() => import("./pages/play/MultiplayerHome"));
const MultiplayerRoom = lazy(() => import("./pages/play/MultiplayerRoom"));
const MyQuizzes = lazy(() => import("./pages/creator/MyQuizzes"));
const QuizEditor = lazy(() => import("./pages/creator/QuizEditor"));
const QuestionBank = lazy(() => import("./pages/creator/QuestionBank"));
const AIAssistant = lazy(() => import("./pages/creator/AIAssistant"));
const Analytics = lazy(() => import("./pages/creator/Analytics"));
const AdminUsers = lazy(() => import("./pages/admin/Users"));
const AdminModeration = lazy(() => import("./pages/admin/Moderation"));
const AdminCategories = lazy(() => import("./pages/admin/Categories"));
const AdminSettings = lazy(() => import("./pages/admin/PlatformSettings"));
const AdminLogs = lazy(() => import("./pages/admin/Logs"));
const AdminReports = lazy(() => import("./pages/admin/Reports"));
const Settings = lazy(() => import("./pages/Settings"));
const Notifications = lazy(() => import("./pages/Notifications"));
const NotFound = lazy(() => import("./pages/NotFound"));

const s = (node: ReactNode) => <Suspense fallback={<Loading />}>{node}</Suspense>;
const creator = (node: ReactNode) => <RequireAuth roles={["creator", "admin"]}>{s(node)}</RequireAuth>;
const admin = (node: ReactNode) => <RequireAuth roles={["admin"]}>{s(node)}</RequireAuth>;

function DashboardSwitch() {
  const { user } = useAuth();
  return s(user?.role === "student" ? <StudentDashboard /> : <CreatorDashboard />);
}

const router = createBrowserRouter([
  { path: "/login", element: <GuestOnly>{s(<Login />)}</GuestOnly> },
  { path: "/register", element: <GuestOnly>{s(<Register />)}</GuestOnly> },
  { path: "/forgot-password", element: s(<ForgotPassword />) },
  { path: "/reset-password", element: s(<ResetPassword />) },
  // full-screen play views
  { path: "/play/:attemptId", element: <RequireAuth>{s(<SoloPlay />)}</RequireAuth> },
  { path: "/multiplayer/:code", element: <RequireAuth>{s(<MultiplayerRoom />)}</RequireAuth> },
  {
    path: "/",
    element: (
      <RequireAuth>
        <AppLayout />
      </RequireAuth>
    ),
    children: [
      { index: true, element: <Navigate to="/dashboard" replace /> },
      { path: "dashboard", element: <DashboardSwitch /> },
      { path: "learn", element: s(<StudentDashboard />) },
      { path: "quizzes", element: s(<BrowseQuizzes />) },
      { path: "quizzes/:id", element: s(<QuizDetail />) },
      { path: "assigned", element: s(<Assigned />) },
      { path: "attempts", element: s(<Attempts />) },
      { path: "attempts/:id/result", element: s(<AttemptResult />) },
      { path: "results", element: s(<Results />) },
      { path: "achievements", element: s(<Achievements />) },
      { path: "multiplayer", element: s(<MultiplayerHome />) },
      { path: "settings", element: s(<Settings />) },
      { path: "notifications", element: s(<Notifications />) },
      { path: "creator/quizzes", element: creator(<MyQuizzes />) },
      { path: "creator/quizzes/:id/edit", element: creator(<QuizEditor />) },
      { path: "creator/bank", element: creator(<QuestionBank />) },
      { path: "creator/ai", element: creator(<AIAssistant />) },
      { path: "creator/analytics", element: creator(<Analytics />) },
      { path: "creator/analytics/:quizId", element: creator(<Analytics />) },
      { path: "admin", element: admin(<AdminDashboard />) },
      { path: "admin/users", element: admin(<AdminUsers />) },
      { path: "admin/quizzes", element: admin(<AdminModeration />) },
      { path: "admin/categories", element: admin(<AdminCategories />) },
      { path: "admin/settings", element: admin(<AdminSettings />) },
      { path: "admin/logs", element: admin(<AdminLogs />) },
      { path: "admin/reports", element: admin(<AdminReports />) },
      { path: "*", element: s(<NotFound />) },
    ],
  },
]);

export default function App() {
  return (
    <PreferencesProvider>
      <ToastProvider>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
      </ToastProvider>
    </PreferencesProvider>
  );
}
