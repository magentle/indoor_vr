# Lobby surface polish

The accepted geometry is retained. Explore zone is moved inward and rotated toward arrival; guide zone faces the arrival path. Central circulation remains clear. Floor-joint objects are disabled, not deleted.

Installed textures (Poly Haven, CC0):

- Wood Table — Dimitrios Savva: https://polyhaven.com/a/wood_table (1K diffuse, wood surfaces)
- White Plaster 02 — Rob Tuytel: https://polyhaven.com/a/white_plaster_02 (1K diffuse, tinted wall/floor surfaces)
- Denim Fabric — Rob Tuytel: https://polyhaven.com/a/denim_fabric (1K OpenGL normal only, sage upholstery and rugs)

Downloaded but not assigned after visual review: Grey Plaster (Rob Tuytel, https://polyhaven.com/a/grey_plaster), Fabric Pattern 07 (https://polyhaven.com/a/fabric_pattern_07); both CC0. They can be removed from the asset folder if no longer needed.

Textures are compressed, mipmapped, trilinear, anisotropy 4, maximum 1024. Physical-scale cube UV meshes are saved as assets so scene reloads preserve mapping. No displacement, additional realtime lights or realtime shadows are introduced. Actual headset FPS is not measured.

Editor menu: Tools / SmartLayout / Polish Welcome Lobby. Source: WelcomeLobbyPolish.cs. Run only in edit mode. The tool preserves and groups existing objects and can be applied again without duplicating zones.

Before editing, the live scene including unsaved edits was backed up to Assets/SmartLayoutLobby/Backups/BeforeSurfacePolish.unity. Original material files were copied into backend backups/lobby-polish-20260909.
