import {
  lazy,
  Suspense,
  type ComponentType,
  type LazyExoticComponent,
} from "react";
import { createBrowserRouter, Navigate } from "react-router";

import { ChangePasswordPage } from "@/features/auth/ChangePasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { AppShell } from "@/features/layout/AppShell";
import {
  RequireAuth,
  RequirePermission,
  RequireStaff,
  RequireStudent,
} from "@/shared/auth/guards";
import { Skeleton } from "@/shared/ui/primitives";

import { RouteError } from "./RouteError";

// Feature pages are split into their own chunks so the login screen loads fast.
const DashboardPage = lazy(() =>
  import("@/features/dashboard/DashboardPage").then((m) => ({
    default: m.DashboardPage,
  })),
);
const PeoplePage = lazy(() =>
  import("@/features/people/PeoplePage").then((m) => ({
    default: m.PeoplePage,
  })),
);
const BranchesPage = lazy(() =>
  import("@/features/branches/BranchesPage").then((m) => ({
    default: m.BranchesPage,
  })),
);
const RolesPage = lazy(() =>
  import("@/features/roles/RolesPage").then((m) => ({ default: m.RolesPage })),
);
const ActivityPage = lazy(() =>
  import("@/features/activity/ActivityPage").then((m) => ({
    default: m.ActivityPage,
  })),
);
const CoursesPage = lazy(() =>
  import("@/features/courses/CoursesPage").then((m) => ({
    default: m.CoursesPage,
  })),
);
const CourseEditorPage = lazy(() =>
  import("@/features/courses/CourseEditorPage").then((m) => ({
    default: m.CourseEditorPage,
  })),
);
const GroupsPage = lazy(() =>
  import("@/features/groups/GroupsPage").then((m) => ({
    default: m.GroupsPage,
  })),
);
const GroupDetailPage = lazy(() =>
  import("@/features/groups/GroupDetailPage").then((m) => ({
    default: m.GroupDetailPage,
  })),
);
const StudentGroupPage = lazy(() =>
  import("@/features/cabinet/StudentGroupPage").then((m) => ({
    default: m.StudentGroupPage,
  })),
);
const StudentLessonPage = lazy(() =>
  import("@/features/cabinet/StudentLessonPage").then((m) => ({
    default: m.StudentLessonPage,
  })),
);
const AssignmentPage = lazy(() =>
  import("@/features/assignments/AssignmentPage").then((m) => ({
    default: m.AssignmentPage,
  })),
);
const QuizPage = lazy(() =>
  import("@/features/quizzes/QuizPage").then((m) => ({
    default: m.QuizPage,
  })),
);
const StudentQuizPage = lazy(() =>
  import("@/features/cabinet/StudentQuizPage").then((m) => ({
    default: m.StudentQuizPage,
  })),
);
const PaymentsPage = lazy(() =>
  import("@/features/payments/PaymentsPage").then((m) => ({
    default: m.PaymentsPage,
  })),
);
const ReviewsPage = lazy(() =>
  import("@/features/assignments/ReviewsPage").then((m) => ({
    default: m.ReviewsPage,
  })),
);
const StudentAssignmentPage = lazy(() =>
  import("@/features/cabinet/StudentAssignmentPage").then((m) => ({
    default: m.StudentAssignmentPage,
  })),
);
const RewardsPage = lazy(() =>
  import("@/features/rewards/RewardsPage").then((m) => ({
    default: m.RewardsPage,
  })),
);
const StudentRewardsPage = lazy(() =>
  import("@/features/cabinet/StudentRewardsPage").then((m) => ({
    default: m.StudentRewardsPage,
  })),
);
const ReportsPage = lazy(() =>
  import("@/features/reports/ReportsPage").then((m) => ({
    default: m.ReportsPage,
  })),
);
const SchedulePage = lazy(() =>
  import("@/features/schedule/SchedulePage").then((m) => ({
    default: m.SchedulePage,
  })),
);
const StudentSchedulePage = lazy(() =>
  import("@/features/cabinet/StudentSchedulePage").then((m) => ({
    default: m.StudentSchedulePage,
  })),
);
const StudentProgressPage = lazy(() =>
  import("@/features/progress/StudentProgressPage").then((m) => ({
    default: m.StudentProgressPage,
  })),
);
const MyProgressPage = lazy(() =>
  import("@/features/cabinet/StudentProgressPage").then((m) => ({
    default: m.MyProgressPage,
  })),
);
const LeadsPage = lazy(() =>
  import("@/features/leads/LeadsPage").then((m) => ({
    default: m.LeadsPage,
  })),
);
const CertificatePage = lazy(() =>
  import("@/features/certificates/CertificatePage").then((m) => ({
    default: m.CertificatePage,
  })),
);
const MyCertificatePage = lazy(() =>
  import("@/features/certificates/CertificatePage").then((m) => ({
    default: m.MyCertificatePage,
  })),
);
const VerifyPage = lazy(() =>
  import("@/features/certificates/VerifyPage").then((m) => ({
    default: m.VerifyPage,
  })),
);
const CabinetPage = lazy(() =>
  import("@/features/cabinet/CabinetPage").then((m) => ({
    default: m.CabinetPage,
  })),
);

function PageFallback() {
  return (
    <div className="grid gap-4">
      <Skeleton className="h-10 w-64" />
      <Skeleton className="h-72 rounded-2xl" />
    </div>
  );
}

function page<P extends object>(
  Component: LazyExoticComponent<ComponentType<P>>,
  props: P,
  permission?: string,
) {
  const element = (
    <Suspense fallback={<PageFallback />}>
      {/* key resets page state when two routes share a component (staff/students) */}
      <Component key={permission} {...props} />
    </Suspense>
  );
  return permission ? (
    <RequirePermission permission={permission}>{element}</RequirePermission>
  ) : (
    element
  );
}

export const router = createBrowserRouter([
  {
    errorElement: <RouteError />,
    children: [
      { path: "/login", element: <LoginPage /> },
      { path: "/change-password", element: <ChangePasswordPage /> },
      // Public: anyone can check a certificate code.
      { path: "/verify", element: page(VerifyPage, {}) },
      { path: "/verify/:code", element: page(VerifyPage, {}) },
      {
        element: <RequireAuth />,
        children: [
          {
            element: <RequireStaff />,
            children: [
              {
                element: <AppShell />,
                children: [
                  { index: true, element: page(DashboardPage, {}) },
                  {
                    path: "staff",
                    element: page(PeoplePage, { kind: "staff" }, "staff.view"),
                  },
                  {
                    path: "students",
                    element: page(
                      PeoplePage,
                      { kind: "students" },
                      "student.view",
                    ),
                  },
                  {
                    path: "students/:studentId/progress",
                    element: page(StudentProgressPage, {}, "student.view"),
                  },
                  {
                    path: "leads",
                    element: page(LeadsPage, {}, "lead.view"),
                  },
                  {
                    path: "certificates/:certId",
                    element: page(CertificatePage, {}, "group.view"),
                  },
                  {
                    path: "branches",
                    element: page(BranchesPage, {}, "branch.view"),
                  },
                  {
                    path: "roles",
                    element: page(RolesPage, {}, "role.view"),
                  },
                  {
                    path: "courses",
                    element: page(CoursesPage, {}, "course.view"),
                  },
                  {
                    path: "courses/:courseId",
                    element: page(CourseEditorPage, {}, "course.view"),
                  },
                  {
                    path: "groups",
                    element: page(GroupsPage, {}, "group.view"),
                  },
                  {
                    path: "groups/:groupId",
                    element: page(GroupDetailPage, {}, "group.view"),
                  },
                  {
                    path: "assignments/:assignmentId",
                    element: page(AssignmentPage, {}, "group.view"),
                  },
                  {
                    path: "quizzes/:quizId",
                    element: page(QuizPage, {}, "group.view"),
                  },
                  {
                    path: "reviews",
                    element: page(ReviewsPage, {}, "submission.grade"),
                  },
                  {
                    path: "payments",
                    element: page(PaymentsPage, {}, "payment.view"),
                  },
                  {
                    path: "schedule",
                    element: page(SchedulePage, {}, "group.view"),
                  },
                  {
                    path: "reports",
                    element: page(ReportsPage, {}, "group.view"),
                  },
                  {
                    path: "rewards",
                    element: page(RewardsPage, {}, "reward.manage"),
                  },
                  {
                    path: "activity",
                    element: page(ActivityPage, {}, "audit.view"),
                  },
                ],
              },
            ],
          },
          {
            element: <RequireStudent />,
            children: [
              { path: "cabinet", element: page(CabinetPage, {}) },
              {
                path: "cabinet/groups/:groupId",
                element: page(StudentGroupPage, {}),
              },
              {
                path: "cabinet/lessons/:lessonId",
                element: page(StudentLessonPage, {}),
              },
              {
                path: "cabinet/assignments/:assignmentId",
                element: page(StudentAssignmentPage, {}),
              },
              {
                path: "cabinet/quizzes/:quizId",
                element: page(StudentQuizPage, {}),
              },
              {
                path: "cabinet/schedule",
                element: page(StudentSchedulePage, {}),
              },
              {
                path: "cabinet/rewards",
                element: page(StudentRewardsPage, {}),
              },
              {
                path: "cabinet/progress",
                element: page(MyProgressPage, {}),
              },
              {
                path: "cabinet/certificates/:certId",
                element: page(MyCertificatePage, {}),
              },
            ],
          },
        ],
      },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
