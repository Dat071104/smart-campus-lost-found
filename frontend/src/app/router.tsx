import { createBrowserRouter, Navigate } from "react-router-dom";

import { LayoutShell } from "./layout-shell";
import { CreatePostPage } from "../routes/create-post-page";
import { FeedPage } from "../routes/feed-page";
import { MyPostsPage } from "../routes/my-posts-page";
import { NotificationsPage } from "../routes/notifications-page";
import { ProfilePage } from "../routes/profile-page";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <LayoutShell />,
    children: [
      {
        index: true,
        element: <Navigate to="/feed" replace />
      },
      {
        path: "feed",
        element: <FeedPage />
      },
      {
        path: "create-post",
        element: <CreatePostPage />
      },
      {
        path: "my-posts",
        element: <MyPostsPage />
      },
      {
        path: "notifications",
        element: <NotificationsPage />
      },
      {
        path: "profile",
        element: <ProfilePage />
      }
    ]
  }
]);
