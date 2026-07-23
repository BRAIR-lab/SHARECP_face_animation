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

"""ament_python packaging for the ROS 2 build.

The repository doubles as a plain Python library and as a ROS 2 package: clone
it into ``<workspace>/src`` and ``colcon build`` picks it up from here, while
``python demo.py`` keeps working without ROS installed.
"""

from glob import glob

from setuptools import find_packages, setup

package_name = "sharecp_face_animation"

setup(
    name=package_name,
    version="1.0.0",
    packages=find_packages(include=[package_name, f"{package_name}.*"]),
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package_name}"]),
        (f"share/{package_name}", ["package.xml"]),
        (f"share/{package_name}/launch", glob("launch/*.launch.py")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Enrico Donato",
    maintainer_email="enrico.donato@santannapisa.it",
    description="Expressive procedurally animated robot eyes, with a ROS 2 node.",
    license="Apache-2.0",   # keep in sync with package.xml and LICENSE
    entry_points={
        "console_scripts": [
            "eyes_node = sharecp_face_animation.ros.eyes_node:main",
            "eyes_demo = sharecp_face_animation.demo:main",
        ],
    },
)
