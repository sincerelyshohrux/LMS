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
                    path: "branches",
                    element: page(BranchesPage, {}, "branch.view"),
                  },
                  {
                    path: "roles",
                    element: page(RolesPage, {}, "role.view"),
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
            children: [{ path: "cabinet", element: page(CabinetPage, {}) }],
          },
        ],
      },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
