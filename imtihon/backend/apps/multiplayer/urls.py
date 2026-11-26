from django.urls import path

from . import views

urlpatterns = [
    path("rooms/", views.RoomListCreateView.as_view(), name="room-list"),
    path("rooms/join/", views.JoinRoomView.as_view(), name="room-join"),
    path("rooms/<str:code>/", views.RoomDetailView.as_view(), name="room-detail"),
]
