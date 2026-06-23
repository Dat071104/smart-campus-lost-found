import { createBrowserRouter, Navigate } from "react-router-dom";

import { LayoutShell } from "./layout-shell";
import { CreatePostPage } from "../routes/create-post-page";
import { AdminPage } from "../routes/admin-page";
import { FeedPage } from "../routes/feed-page";
import { PostDetailPage } from "../routes/post-detail-page";
import { LoginPage } from "../routes/login-page";
import { MyPostsPage } from "../routes/my-posts-page";
import { NotificationsPage } from "../routes/notifications-page";
import { ProfilePage } from "../routes/profile-page";
import { RegisterPage } from "../routes/register-page";
import { ChatPage } from "../routes/chat-page";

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
        path: "posts/:postId",
        element: <PostDetailPage />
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
        path: "chat",
        element: <ChatPage />
      },
      {
        path: "chat/:conversationId",
        element: <ChatPage />
      },
      {
        path: "notifications",
        element: <NotificationsPage />
      },
      {
        path: "profile",
        element: <ProfilePage />
      },
      {
        path: "login",
        element: <LoginPage />
      },
      {
        path: "register",
        element: <RegisterPage />
      },
      {
        path: "admin",
        element: <AdminPage />
      }
    ]
  }
]);
