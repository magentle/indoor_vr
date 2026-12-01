import type { ThreeEvent } from '@react-three/fiber';
import * as THREE from 'three';

interface GeneratedRoomShellProps {
  width: number;
  depth: number;
  height: number;
  center?: [number, number, number];
  showFloor: boolean;
  showWalls: boolean;
  onFloorClick: (event: ThreeEvent<MouseEvent>) => void;
}

const FLOOR_COLOR = '#FFEAD6';
const WALL_COLOR = '#E5CEB8';
const BASEBOARD_COLOR = '#F4EADC';
const BASEBOARD_HEIGHT = 0.1;
const BASEBOARD_THICKNESS = 0.02;

/**
 * Compatibility fallback ONLY for models without authored floors or walls.
 * Complete example rooms retain their original materials and structure.
 *
 * It is built the same way as the empty room: four single-sided planes facing
 * inwards, a floor, baseboards, and no ceiling. Because each wall only exists
 * as a front face on the inside, a wall between the camera and the room is a
 * backface and drops out, while the far walls stay visible — so orbiting never
 * gets blocked, from any angle. (This used to be two solid boxes on the -x/-z
 * sides, which blocked the view as soon as the camera swung round to them, and
 * left the other two sides of the room open.)
 */
export default function GeneratedRoomShell({
  width,
  depth,
  height,
  center = [0, 0, 0],
  showFloor,
  showWalls,
  onFloorClick,
}: GeneratedRoomShellProps) {
  const [cx, floorY, cz] = center;
  const wallY = floorY + height / 2;
  const halfWidth = width / 2;
  const halfDepth = depth / 2;

  return (
    <group name="GeneratedRoomShell">
      {showFloor && (
        <mesh
          name="GeneratedFloor"
          position={[cx, floorY, cz]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
          onClick={(event) => { event.stopPropagation(); onFloorClick(event); }}
        >
          <planeGeometry args={[width, depth]} />
          <meshStandardMaterial color={FLOOR_COLOR} roughness={0.8} />
        </mesh>
      )}

      {showWalls && (
        <>
          {/* Back wall (north) — planeGeometry already points at +z, into the room. */}
          <mesh name="GeneratedBackWall" position={[cx, wallY, cz - halfDepth]} receiveShadow>
            <planeGeometry args={[width, height]} />
            <meshStandardMaterial color={WALL_COLOR} roughness={0.9} side={THREE.FrontSide} />
          </mesh>

          {/* Front wall (south) — rotate 180° about Y so it faces back inwards. */}
          <mesh
            name="GeneratedFrontWall"
            position={[cx, wallY, cz + halfDepth]}
            rotation={[0, Math.PI, 0]}
            receiveShadow
          >
            <planeGeometry args={[width, height]} />
            <meshStandardMaterial color={WALL_COLOR} roughness={0.9} side={THREE.FrontSide} />
          </mesh>

          {/* Left wall (west) — rotate +90° about Y so the normal points at +x. */}
          <mesh
            name="GeneratedLeftWall"
            position={[cx - halfWidth, wallY, cz]}
            rotation={[0, Math.PI / 2, 0]}
            receiveShadow
          >
            <planeGeometry args={[depth, height]} />
            <meshStandardMaterial color={WALL_COLOR} roughness={0.9} side={THREE.FrontSide} />
          </mesh>

          {/* Right wall (east) — rotate -90° about Y so the normal points at -x. */}
          <mesh
            name="GeneratedRightWall"
            position={[cx + halfWidth, wallY, cz]}
            rotation={[0, -Math.PI / 2, 0]}
            receiveShadow
          >
            <planeGeometry args={[depth, height]} />
            <meshStandardMaterial color={WALL_COLOR} roughness={0.9} side={THREE.FrontSide} />
          </mesh>

          {/* Baseboards, as on the empty room. */}
          <group name="GeneratedBaseboards">
            <mesh name="GeneratedBackBaseboard" position={[cx, floorY + BASEBOARD_HEIGHT / 2, cz - halfDepth + BASEBOARD_THICKNESS / 2]}>
              <boxGeometry args={[width, BASEBOARD_HEIGHT, BASEBOARD_THICKNESS]} />
              <meshStandardMaterial color={BASEBOARD_COLOR} />
            </mesh>
            <mesh name="GeneratedFrontBaseboard" position={[cx, floorY + BASEBOARD_HEIGHT / 2, cz + halfDepth - BASEBOARD_THICKNESS / 2]}>
              <boxGeometry args={[width, BASEBOARD_HEIGHT, BASEBOARD_THICKNESS]} />
              <meshStandardMaterial color={BASEBOARD_COLOR} />
            </mesh>
            <mesh name="GeneratedLeftBaseboard" position={[cx - halfWidth + BASEBOARD_THICKNESS / 2, floorY + BASEBOARD_HEIGHT / 2, cz]}>
              <boxGeometry args={[BASEBOARD_THICKNESS, BASEBOARD_HEIGHT, depth]} />
              <meshStandardMaterial color={BASEBOARD_COLOR} />
            </mesh>
            <mesh name="GeneratedRightBaseboard" position={[cx + halfWidth - BASEBOARD_THICKNESS / 2, floorY + BASEBOARD_HEIGHT / 2, cz]}>
              <boxGeometry args={[BASEBOARD_THICKNESS, BASEBOARD_HEIGHT, depth]} />
              <meshStandardMaterial color={BASEBOARD_COLOR} />
            </mesh>
          </group>
        </>
      )}
    </group>
  );
}
