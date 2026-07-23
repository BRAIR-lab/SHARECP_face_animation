# Copyright 2026 Enrico Donato
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

r"""Launch the robot eyes.

    ros2 launch sharecp_face_animation eyes.launch.py
    ros2 launch sharecp_face_animation eyes.launch.py fullscreen:=true style:=flat
    ros2 launch sharecp_face_animation eyes.launch.py face:=false

The camera itself is *not* started here: run your camera driver separately, so
the eyes simply consume whatever it publishes. For an Intel RealSense D435i::

    ros2 launch realsense2_camera rs_launch.py enable_color:=true
    ros2 launch sharecp_face_animation eyes.launch.py \\
        image_topic:=/camera/camera/color/image_raw

(Check the actual topic name with ``ros2 topic list`` -- it changed between
realsense2_camera releases.)
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

#: Launch arguments mapped straight onto the node's parameters.
_ARGUMENTS = {
    "width": ("1280", "window width in pixels"),
    "height": ("720", "window height in pixels"),
    "fullscreen": ("false", "start fullscreen"),
    "supersample": ("2", "anti-aliasing factor; 1 is cheapest"),
    "emotion": ("neutral", "emotion to start in"),
    "style": ("enhanced", "enhanced | flat"),
    "audio": ("true", "enable sound"),
    "volume": ("0.5", "sound volume 0..1"),
    "sound_pack": ("chirp", "chirp | voice"),
    "face": ("true", "follow a face from the image topic"),
    "image_topic": ("/camera/color/image_raw", "sensor_msgs/Image to detect in"),
    "show_camera_preview": ("true", "draw the camera inset"),
}


def generate_launch_description() -> LaunchDescription:
    """Declare the arguments and start the eyes node with them."""
    arguments = [
        DeclareLaunchArgument(name, default_value=default, description=description)
        for name, (default, description) in _ARGUMENTS.items()
    ]
    parameters = {name: LaunchConfiguration(name) for name in _ARGUMENTS}
    # The node calls it enable_face_tracking; 'face' is friendlier to type.
    parameters["enable_face_tracking"] = parameters.pop("face")

    return LaunchDescription(arguments + [
        Node(
            package="sharecp_face_animation",
            executable="eyes_node",
            name="robot_eyes",
            output="screen",
            parameters=[parameters],
        ),
    ])
